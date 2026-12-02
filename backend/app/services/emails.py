import re
from datetime import datetime, timedelta, timezone
from email import message_from_bytes
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bs4 import BeautifulSoup

from app.core.config import settings
from app.integrations.gmail.imap_client import (
    ImapAuthenticationError,
    ImapClient,
    ImapConnectionError,
    ImapError,
    ImapMailboxError,
    ImapSearchError,
)
from app.schemas.emails import EmailSync, EmailSyncResponse

# Termos desta versão. Novas categorias entram nesta lista.
PALAVRAS_CHAVE_CANDIDATURA = [
    # Português - Confirmação de candidatura
    "candidatura recebida",
    "inscrição confirmada",
    "confirmação de candidatura",
    "recebemos sua candidatura",
    "inscrição realizada",
    "candidatura confirmada",
    # Português - Atualização de candidatura
    "status da candidatura",
    "atualização da candidatura",
    "atualização do processo seletivo",
    "próximas etapas do processo seletivo",
    "processo seletivo",
    # Inglês - Application Confirmation
    "application received",
    "application confirmed",
    "thank you for applying",
    "thanks for your application",
    "we received your application",
    "your application has been received",
    # Inglês - Application Updates
    "application status",
    "application update",
    "hiring process update",
    "recruitment process update",
    "next steps in the hiring process",
]

# Relógios de remetentes costumam adiantar alguns minutos.
_TOLERANCIA_FUTURO = timedelta(minutes=5)


class EmailCollectionError(Exception):
    def __init__(self, detail: str, status_code: int) -> None:
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


def coletar_emails(horas: int | None = None) -> EmailSyncResponse:
    intervalo = settings.LIMITE_TEMPO_HORAS if horas is None else horas
    if intervalo < 1:
        raise EmailCollectionError(
            "O intervalo de horas deve ser maior que zero.",
            422,
        )

    usuario = settings.IMAP_USER.strip()
    senha = settings.IMAP_PASSWORD.get_secret_value()
    if not usuario or not senha:
        raise EmailCollectionError(
            "Credenciais IMAP não configuradas.",
            503,
        )

    fuso = _fuso_configurado()
    agora_utc = datetime.now(timezone.utc)
    limite_utc = agora_utc - timedelta(hours=intervalo)
    desde = min(limite_utc.date(), limite_utc.astimezone(fuso).date())

    try:
        with ImapClient(
            host=settings.IMAP_SERVER,
            port=settings.IMAP_PORT,
            username=usuario,
            password=senha,
            mailbox=settings.IMAP_MAILBOX or "INBOX",
        ) as cliente:
            uids = cliente.search_uids(desde, PALAVRAS_CHAVE_CANDIDATURA)
            emails = _ler_mensagens(
                cliente,
                uids,
                limite_utc,
                agora_utc,
                fuso,
            )
    except ImapAuthenticationError as exc:
        raise EmailCollectionError(
            "Não foi possível autenticar na conta de e-mail.",
            400,
        ) from exc
    except ImapMailboxError as exc:
        raise EmailCollectionError(
            "Marcador de e-mail não encontrado.",
            400,
        ) from exc
    except ImapSearchError as exc:
        raise EmailCollectionError(
            "Falha ao pesquisar mensagens no servidor de e-mail.",
            502,
        ) from exc
    except ImapConnectionError as exc:
        raise EmailCollectionError(
            "Não foi possível conectar ao servidor de e-mail.",
            502,
        ) from exc
    except ImapError as exc:
        raise EmailCollectionError(
            "Falha ao coletar os e-mails.",
            502,
        ) from exc

    return EmailSyncResponse(total_emails=len(emails), emails=emails)


def _fuso_configurado() -> ZoneInfo:
    try:
        return ZoneInfo(settings.TIMEZONE)
    except ZoneInfoNotFoundError as exc:
        raise EmailCollectionError("Fuso horário configurado é inválido.", 500) from exc


def _ler_mensagens(
    cliente: ImapClient,
    uids: set[str],
    limite_utc: datetime,
    agora_utc: datetime,
    fuso: ZoneInfo,
) -> list[EmailSync]:
    emails: list[EmailSync] = []
    falhas_leitura = 0
    ordenados = sorted(uids, key=lambda uid: int(uid) if uid.isdigit() else 0, reverse=True)

    for uid in ordenados:
        cabecalho = cliente.fetch_header(uid)
        if cabecalho is None:
            falhas_leitura += 1
            continue

        mensagem = message_from_bytes(cabecalho)
        data_utc = _data_em_utc(mensagem.get("Date"))
        if data_utc is None or not _dentro_do_intervalo(data_utc, limite_utc, agora_utc):
            continue

        bruto = cliente.fetch_message(uid)
        if bruto is None:
            falhas_leitura += 1
            continue

        completa = message_from_bytes(bruto)
        emails.append(
            EmailSync(
                uid=uid,
                assunto=decodificar_texto(completa.get("Subject")),
                remetente=decodificar_texto(completa.get("From")),
                data=data_utc.astimezone(fuso),
                conteudo=extrair_conteudo(completa),
            )
        )

    if uids and falhas_leitura == len(uids):
        raise ImapConnectionError("Não foi possível ler as mensagens encontradas.")

    emails.sort(key=lambda item: item.data, reverse=True)
    return emails


def _data_em_utc(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        data = parsedate_to_datetime(valor)
    except (TypeError, ValueError, OverflowError, IndexError):
        return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return data.astimezone(timezone.utc)


def _dentro_do_intervalo(data_utc: datetime, limite_utc: datetime, agora_utc: datetime) -> bool:
    if data_utc < limite_utc:
        return False
    if data_utc > agora_utc + _TOLERANCIA_FUTURO:
        return False
    return True


def decodificar_texto(texto_codificado: str | None) -> str:
    if not texto_codificado:
        return ""

    texto_final = ""
    for parte, encoding in decode_header(texto_codificado):
        if isinstance(parte, bytes):
            charset = encoding or "utf-8"
            try:
                texto_final += parte.decode(charset, errors="replace")
            except LookupError:
                texto_final += parte.decode("utf-8", errors="replace")
        else:
            texto_final += parte
    return texto_final.strip()


def limpar_unicode_escapado(texto: str) -> str:
    return re.sub(
        r"\\u([0-9a-fA-F]{4})",
        lambda match: chr(int(match.group(1), 16)),
        texto,
    )


def extrair_conteudo(msg: Message) -> str:
    corpo_texto = ""
    corpo_html = ""

    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_disposition() == "attachment":
                continue

            content_type = part.get_content_type()
            if content_type not in {"text/plain", "text/html"}:
                continue

            conteudo = _decodificar_payload(part)
            if not conteudo:
                continue

            if content_type == "text/plain" and not corpo_texto:
                corpo_texto = conteudo
            elif content_type == "text/html" and not corpo_html:
                corpo_html = conteudo
    else:
        conteudo = _decodificar_payload(msg)
        if conteudo:
            if msg.get_content_type() == "text/html":
                corpo_html = conteudo
            else:
                corpo_texto = conteudo

    if corpo_texto:
        texto_final = corpo_texto
    elif corpo_html:
        texto_final = _html_para_texto(corpo_html)
    else:
        texto_final = ""

    texto_final = limpar_unicode_escapado(texto_final)
    texto_final = re.sub(r"\r\n|\r", "\n", texto_final)
    texto_final = re.sub(r"\n{3,}", "\n\n", texto_final)
    return texto_final.strip()


def _decodificar_payload(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        bruto = part.get_payload(decode=False)
        return bruto if isinstance(bruto, str) else ""
    if isinstance(payload, str):
        return payload

    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _html_para_texto(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for elemento in soup(["script", "style", "head", "meta", "title"]):
        elemento.decompose()
    return soup.get_text(separator="\n", strip=True)
