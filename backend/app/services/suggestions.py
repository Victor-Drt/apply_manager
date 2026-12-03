import json
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.models.applications import ApplicationStatus, WorkModel
from app.schemas.emails import EmailSync, EmailSyncResponse
from app.schemas.suggestions import ApplicationSuggestion, SuggestionListResponse
from app.services.gemini_service import GeminiClient, GeminiError

_MOCK_PATH = Path(__file__).resolve().parents[1] / "db" / "mocked_emails.json"
_LIMITE_CONTEUDO = 2500
_MODALIDADES = {
    WorkModel.REMOTE: ("remoto", "remote", "home office"),
    WorkModel.HYBRID: ("hibrido", "hybrid"),
    WorkModel.ON_SITE: ("presencial", "on-site", "on site", "onsite"),
}
_EMPRESAS_GENERICAS = {
    "nossa empresa",
    "our company",
    "the company",
    "equipe de recrutamento",
    "talent acquisition team",
    "equipe de pessoas e cultura",
}
_PLATAFORMAS_GENERICAS = {
    "plataforma de recrutamento",
    "nossa plataforma",
    "nossa plataforma de recrutamento",
    "plataforma",
}
_SCHEMA_RESPOSTA = {
    "type": "OBJECT",
    "properties": {
        "resultados": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "uid": {"type": "STRING"},
                    "confirma_candidatura": {"type": "BOOLEAN"},
                    "job_title": {"type": "STRING", "nullable": True},
                    "company_name": {"type": "STRING", "nullable": True},
                    "source": {"type": "STRING", "nullable": True},
                    "application_platform": {"type": "STRING", "nullable": True},
                    "job_url": {"type": "STRING", "nullable": True},
                    "work_model": {
                        "type": "STRING",
                        "nullable": True,
                        "enum": ["remote", "hybrid", "on_site"],
                    },
                    "location": {"type": "STRING", "nullable": True},
                    "contract_type": {"type": "STRING", "nullable": True},
                    "notes": {"type": "STRING", "nullable": True},
                },
                "required": ["uid", "confirma_candidatura"],
            },
        }
    },
    "required": ["resultados"],
}
_INSTRUCAO = """
Você identifica confirmações de candidatura, cadastro ou inscrição em vagas de emprego.

Marque confirma_candidatura como true somente quando o e-mail afirmar que a pessoa se candidatou, inscreveu-se ou teve a candidatura recebida para uma vaga de trabalho.

Marque false para promoções, newsletters, viagens, cursos, marketing e mensagens que apenas ofereçam cancelar inscrição ou unsubscribe. Também marque false quando o e-mail só falar de entrevista, teste, aprovação ou rejeição, sem confirmar o envio da candidatura.

Não invente informação. Use null quando o dado não estiver escrito no e-mail.
Não use o remetente pessoal do candidato como empresa.
A empresa é o empregador somente quando o nome aparece no texto.
A plataforma só pode ser preenchida com um site ou sistema nomeado, como LinkedIn ou Gupy.
O link só pode ser o da vaga ou da candidatura.
work_model só pode ser remote, hybrid ou on_site quando a modalidade estiver explícita.
O título deve ser o cargo da vaga, de preferência como aparece no corpo da mensagem.
notes deve trazer apenas um fato objetivo que não caiba nos outros campos, ou null.
Devolva um item para cada uid recebido.
""".strip()


class SuggestionError(Exception):
    def __init__(self, detail: str, status_code: int) -> None:
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class _Classificacao(BaseModel):
    uid: str
    confirma_candidatura: bool
    job_title: str | None = None
    company_name: str | None = None
    source: str | None = None
    application_platform: str | None = None
    job_url: str | None = None
    work_model: str | None = None
    location: str | None = None
    contract_type: str | None = None
    notes: str | None = None


class _RespostaModelo(BaseModel):
    resultados: list[_Classificacao]


class _Candidata:
    def __init__(self, sugestao: ApplicationSuggestion, encaminhado: bool) -> None:
        self.sugestao = sugestao
        self.encaminhado = encaminhado


def gerar_sugestoes() -> SuggestionListResponse:
    emails = _carregar_mock()
    chave = settings.GEMINI_API_KEY.get_secret_value().strip()
    if not chave:
        raise SuggestionError("A chave do Gemini não está configurada.", 503)

    modelo = settings.GEMINI_MODEL.strip() or "gemini-3.5-flash-lite"
    cliente = GeminiClient(chave, modelo)
    try:
        bruto = cliente.gerar_json(
            _INSTRUCAO,
            _montar_entrada(emails.emails),
            _SCHEMA_RESPOSTA,
        )
    except GeminiError as exc:
        raise SuggestionError(exc.detail, 502) from exc

    try:
        resposta = _RespostaModelo.model_validate(bruto)
    except ValidationError as exc:
        raise SuggestionError("O Gemini retornou uma classificação inválida.", 502) from exc

    por_uid = {item.uid: item for item in emails.emails}
    sugestoes = _montar_sugestoes(resposta.resultados, por_uid)
    unicas = _remover_duplicatas(sugestoes)
    return SuggestionListResponse(
        total_emails=len(emails.emails),
        total_suggestions=len(unicas),
        suggestions=unicas,
    )


def _carregar_mock() -> EmailSyncResponse:
    try:
        return EmailSyncResponse.model_validate_json(
            _MOCK_PATH.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise SuggestionError("Não foi possível ler os e-mails de exemplo.", 500) from exc


def _montar_entrada(emails: list[EmailSync]) -> str:
    itens = [
        {
            "uid": email.uid,
            "assunto": email.assunto,
            "remetente": email.remetente,
            "data": email.data.isoformat(),
            "conteudo": email.conteudo[:_LIMITE_CONTEUDO],
        }
        for email in emails
    ]
    return json.dumps({"emails": itens}, ensure_ascii=False)


def _montar_sugestoes(
    resultados: list[_Classificacao],
    por_uid: dict[str, EmailSync],
) -> list[_Candidata]:
    sugestoes: list[_Candidata] = []
    for resultado in resultados:
        email = por_uid.get(resultado.uid)
        if email is None or not resultado.confirma_candidatura:
            continue
        sugestao = _para_sugestao(resultado, email)
        if sugestao is None:
            continue
        sugestoes.append(_Candidata(sugestao, _encaminhado(email.assunto)))
    return sugestoes


def _para_sugestao(resultado: _Classificacao, email: EmailSync) -> ApplicationSuggestion | None:
    texto = _normalizar(f"{email.assunto}\n{email.remetente}\n{email.conteudo}")
    titulo = _texto_presente(resultado.job_title, texto)
    if titulo is None:
        return None

    empresa = _texto_nomeado(
        resultado.company_name,
        texto,
        _EMPRESAS_GENERICAS,
        email.remetente,
    )
    origem = _texto_nomeado(
        resultado.source,
        texto,
        _PLATAFORMAS_GENERICAS,
        email.remetente,
    )
    plataforma = _texto_nomeado(
        resultado.application_platform,
        texto,
        _PLATAFORMAS_GENERICAS,
        email.remetente,
    )
    if not any((empresa, origem, plataforma)):
        return None

    observacao = _observacao(resultado, texto)
    try:
        return ApplicationSuggestion(
            email_uid=email.uid,
            job_title=titulo,
            company_name=empresa,
            source=origem,
            application_platform=plataforma,
            job_url=_link_presente(resultado.job_url, email.conteudo),
            work_model=_modalidade_presente(resultado.work_model, texto),
            location=_texto_presente(resultado.location, texto),
            status=ApplicationStatus.APPLIED,
            applied_at=email.data,
            notes=observacao,
            salary_expectations=None,
        )
    except ValidationError:
        return None


def _observacao(resultado: _Classificacao, texto: str) -> str | None:
    notas = _texto_presente(resultado.notes, texto)
    contratacao = _texto_presente(resultado.contract_type, texto)
    if contratacao is None:
        return notas
    trecho = f"Contratação: {contratacao}"
    if notas is None:
        return trecho
    if _normalizar(contratacao) in _normalizar(notas):
        return notas
    return f"{notas} {trecho}"


def _remover_duplicatas(candidatas: list[_Candidata]) -> list[ApplicationSuggestion]:
    escolhidas: dict[tuple[str, str], _Candidata] = {}
    for candidata in candidatas:
        chave = _chave(candidata.sugestao)
        atual = escolhidas.get(chave)
        if atual is None or _preferir(candidata, atual):
            escolhidas[chave] = candidata
    return [item.sugestao for item in escolhidas.values()]


def _chave(sugestao: ApplicationSuggestion) -> tuple[str, str]:
    empresa = sugestao.company_name or sugestao.application_platform or sugestao.source or ""
    return (_normalizar(sugestao.job_title), _normalizar(empresa))


def _preferir(nova: _Candidata, atual: _Candidata) -> bool:
    if nova.encaminhado != atual.encaminhado:
        return not nova.encaminhado
    preenchidas_nova = _quantidade_preenchida(nova.sugestao)
    preenchidas_atual = _quantidade_preenchida(atual.sugestao)
    if preenchidas_nova != preenchidas_atual:
        return preenchidas_nova > preenchidas_atual
    if nova.sugestao.applied_at and atual.sugestao.applied_at:
        return nova.sugestao.applied_at < atual.sugestao.applied_at
    return False


def _quantidade_preenchida(sugestao: ApplicationSuggestion) -> int:
    return sum(
        valor is not None and valor != ""
        for valor in (
            sugestao.company_name,
            sugestao.source,
            sugestao.application_platform,
            sugestao.job_url,
            sugestao.work_model,
            sugestao.location,
            sugestao.notes,
        )
    )


def _texto_presente(valor: str | None, texto_normalizado: str) -> str | None:
    limpo = _limpar(valor)
    if limpo is None:
        return None
    if _normalizar(limpo) not in texto_normalizado:
        return None
    return limpo


def _texto_nomeado(
    valor: str | None,
    texto_normalizado: str,
    genericos: set[str],
    remetente: str,
) -> str | None:
    limpo = _texto_presente(valor, texto_normalizado)
    if limpo is None or _normalizar(limpo) in genericos or _eh_remetente(limpo, remetente):
        return None
    return limpo


def _eh_remetente(valor: str, remetente: str) -> bool:
    nome, _, endereco = remetente.partition("<")
    identidades = {_normalizar(nome), _normalizar(endereco.strip("<> "))}
    return _normalizar(valor) in identidades


def _link_presente(valor: str | None, conteudo: str) -> str | None:
    limpo = _limpar(valor)
    if limpo is None or limpo not in conteudo:
        return None
    baixo = limpo.casefold()
    if not baixo.startswith(("http://", "https://")):
        return None
    if any(termo in baixo for termo in ("unsubscribe", "cancelar", "optout")):
        return None
    return limpo


def _modalidade_presente(valor: str | None, texto_normalizado: str) -> WorkModel | None:
    if not valor:
        return None
    try:
        modalidade = WorkModel(valor)
    except ValueError:
        return None
    termos = _MODALIDADES[modalidade]
    if any(termo in texto_normalizado for termo in termos):
        return modalidade
    return None


def _encaminhado(assunto: str) -> bool:
    return _normalizar(assunto).startswith(("fwd:", "fw:", "enc:"))


def _limpar(valor: str | None) -> str | None:
    if valor is None:
        return None
    texto = " ".join(valor.split())
    if not texto or _normalizar(texto) in {"null", "none", "n/a", "nao informado"}:
        return None
    return texto


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(caractere for caractere in sem_acento if not unicodedata.combining(caractere))
    return " ".join(sem_acento.casefold().split())
