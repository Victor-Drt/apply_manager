import imaplib
from datetime import date

_IMAP_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

# O Gmail rejeita pesquisas IMAP com muitos OR aninhados.
_TAMANHO_LOTE = 4


class ImapError(Exception):
    """Falha na comunicação com o servidor IMAP."""


class ImapConnectionError(ImapError):
    """Falha ao conectar ou manter a sessão IMAP."""


class ImapAuthenticationError(ImapError):
    """Credenciais recusadas pelo servidor IMAP."""


class ImapMailboxError(ImapError):
    """Marcador inexistente ou inacessível."""


class ImapSearchError(ImapError):
    """Pesquisa IMAP rejeitada pelo servidor."""


def format_imap_date(value: date) -> str:
    """Formata a data no padrão IMAP, com o mês sempre em inglês."""
    return f"{value.day:02d}-{_IMAP_MONTHS[value.month - 1]}-{value.year}"


def _quote_imap(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _filtro_texto(palavras_chave: list[str]) -> str:
    partes = [f"TEXT {_quote_imap(palavra)}" for palavra in palavras_chave]
    expressao = partes[0]
    for parte in partes[1:]:
        expressao = f"OR {expressao} {parte}"
    return expressao


def _criterio_pesquisa(desde: date, palavras_chave: list[str]) -> str:
    return f"(SINCE {format_imap_date(desde)} {_filtro_texto(palavras_chave)})"


def _em_lotes(itens: list[str], tamanho: int):
    for inicio in range(0, len(itens), tamanho):
        yield itens[inicio : inicio + tamanho]


def _uids_da_resposta(dados) -> set[str]:
    if not dados or not dados[0]:
        return set()
    bruto = dados[0]
    if not isinstance(bruto, (bytes, bytearray)):
        return set()
    return {uid.decode("ascii", errors="ignore") for uid in bruto.split() if uid}


def _literal_da_resposta(dados) -> bytes | None:
    if not dados:
        return None
    for item in dados:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
            return bytes(item[1])
    return None


def _argumento_marcador(marcador: str) -> str:
    if marcador.upper() == "INBOX":
        return "INBOX"
    return _quote_imap(marcador)


class ImapClient:
    """Cliente IMAP com sessão somente leitura e busca por UID."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        mailbox: str = "INBOX",
        timeout: int = 30,
    ):
        self.host = host
        self.port = port
        self.username = username
        self._password = password
        self.mailbox = mailbox
        self.timeout = timeout
        self._conn: imaplib.IMAP4_SSL | None = None

    def __repr__(self) -> str:
        return (
            f"ImapClient(host={self.host!r}, port={self.port!r}, "
            f"user={self.username!r}, mailbox={self.mailbox!r})"
        )

    def __enter__(self) -> "ImapClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def connect(self) -> None:
        try:
            self._conn = imaplib.IMAP4_SSL(self.host, self.port, timeout=self.timeout)
        except (OSError, imaplib.IMAP4.error) as exc:
            self.close()
            raise ImapConnectionError("Não foi possível conectar ao servidor IMAP.") from exc

        try:
            self._conn.login(self.username, self._password)
        except imaplib.IMAP4.error as exc:
            self.close()
            raise ImapAuthenticationError(
                "Não foi possível autenticar na conta de e-mail."
            ) from exc

        status, _ = self._conn.select(_argumento_marcador(self.mailbox), readonly=True)
        if status != "OK":
            self.close()
            raise ImapMailboxError(f"Marcador '{self.mailbox}' não encontrado.")

    def close(self) -> None:
        conn = self._conn
        self._conn = None
        if conn is None:
            return
        try:
            conn.logout()
        except Exception:
            try:
                conn.shutdown()
            except Exception:
                pass

    def search_uids(self, desde: date, palavras_chave: list[str]) -> set[str]:
        if not palavras_chave:
            return set()

        ascii_palavras = [palavra for palavra in palavras_chave if palavra.isascii()]
        unicode_palavras = [palavra for palavra in palavras_chave if not palavra.isascii()]

        uids: set[str] = set()
        falhas = 0
        falhas += self._acumular(
            uids,
            desde,
            ascii_palavras,
            self._pesquisar_ascii,
            _TAMANHO_LOTE,
        )
        falhas += self._acumular(
            uids,
            desde,
            unicode_palavras,
            self._pesquisar_unicode,
            1,
        )

        if falhas == len(palavras_chave):
            raise ImapSearchError("Falha ao pesquisar mensagens no servidor IMAP.")

        return uids

    def fetch_header(self, uid: str) -> bytes | None:
        return self._fetch(uid, "(BODY.PEEK[HEADER.FIELDS (DATE SUBJECT FROM)])")

    def fetch_message(self, uid: str) -> bytes | None:
        return self._fetch(uid, "(BODY.PEEK[])")

    def _acumular(self, uids, desde, palavras, pesquisar, tamanho_lote: int) -> int:
        falhas = 0
        for lote in _em_lotes(palavras, tamanho_lote):
            try:
                uids.update(pesquisar(desde, lote))
            except imaplib.IMAP4.abort as exc:
                raise ImapConnectionError("A conexão IMAP foi interrompida.") from exc
            except imaplib.IMAP4.error:
                if len(lote) == 1:
                    falhas += 1
                    continue
                for palavra in lote:
                    try:
                        uids.update(pesquisar(desde, [palavra]))
                    except imaplib.IMAP4.abort as exc:
                        raise ImapConnectionError(
                            "A conexão IMAP foi interrompida."
                        ) from exc
                    except imaplib.IMAP4.error:
                        falhas += 1
        return falhas

    def _pesquisar_ascii(self, desde: date, palavras_chave: list[str]) -> set[str]:
        criterio = _criterio_pesquisa(desde, palavras_chave)
        status, dados = self._require_conn().uid("SEARCH", criterio)
        if status != "OK":
            raise imaplib.IMAP4.error("Pesquisa IMAP recusada.")
        return _uids_da_resposta(dados)

    def _pesquisar_unicode(self, desde: date, palavras_chave: list[str]) -> set[str]:
        # O Gmail aceita um único literal UTF-8 por comando.
        palavra = palavras_chave[0]
        conn = self._require_conn()
        conn.literal = _quote_imap(palavra).encode("utf-8")
        status, dados = conn.uid(
            "SEARCH",
            "CHARSET",
            "UTF-8",
            f"SINCE {format_imap_date(desde)}",
            "TEXT",
        )
        if status != "OK":
            raise imaplib.IMAP4.error("Pesquisa IMAP recusada.")
        return _uids_da_resposta(dados)

    def _fetch(self, uid: str, consulta: str) -> bytes | None:
        conn = self._require_conn()
        try:
            status, dados = conn.uid("FETCH", uid, consulta)
        except imaplib.IMAP4.abort as exc:
            raise ImapConnectionError("A conexão IMAP foi interrompida.") from exc
        if status != "OK":
            return None
        return _literal_da_resposta(dados)

    def _require_conn(self) -> imaplib.IMAP4_SSL:
        if self._conn is None:
            raise ImapConnectionError("A conexão IMAP não está aberta.")
        return self._conn
