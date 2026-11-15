"""
Le o JSON do webhook da Evolution API (v2.3.7) e devolve so o que o bot usa.

Funcoes puras (sem banco, sem HTTP): recebem o dicionario do webhook e
devolvem MensagemRecebida (telefone, texto, id) ou MensagemIgnorada (motivo).
As regras vieram das capturas reais da Etapa 4A.
"""

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, ValidationError

EVENTO_MENSAGEM = "messages.upsert"
SUFIXO_TELEFONE = "@s.whatsapp.net"  # conversa individual identificada pelo numero
LIMITE_TEXTO = 4000  # caracteres guardados/ecoados por mensagem

# Tipos de midia que recebem a resposta "so entendo texto". Outros tipos
# (reacao, edicao, apagar mensagem...) sao ignorados em silencio.
TIPOS_MIDIA = {
    "imageMessage",
    "audioMessage",
    "videoMessage",
    "documentMessage",
    "documentWithCaptionMessage",
    "stickerMessage",
}


# extra="ignore" (excecao consciente ao extra="forbid" do projeto): o payload
# da Evolution traz dezenas de campos que nao usamos e que mudam entre versoes.
# Validamos so os campos lidos; o resto e descartado.
class _Chave(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    remoteJid: str
    remoteJidAlt: str | None = None
    fromMe: bool  # obrigatorio: sem ele nao da para saber se foi o proprio bot


class _Dados(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: _Chave
    messageType: str = ""
    message: dict | None = None


class _Webhook(BaseModel):
    model_config = ConfigDict(extra="ignore")
    event: str
    data: _Dados


@dataclass(frozen=True)
class MensagemRecebida:
    """Mensagem individual que o bot deve tratar."""
    id_externo: str
    telefone: str           # so digitos, com DDI 55
    tipo: str               # "texto" ou "midia"
    texto: str | None = None


@dataclass(frozen=True)
class MensagemIgnorada:
    """Webhook que o bot nao responde; `motivo` nunca contem dado pessoal."""
    motivo: str


def escolher_jid_telefone(chave: _Chave) -> str | None:
    """Devolve o JID que termina em @s.whatsapp.net (remoteJid ou remoteJidAlt)."""
    for jid in (chave.remoteJid, chave.remoteJidAlt):
        if jid and jid.endswith(SUFIXO_TELEFONE):
            return jid
    return None


def telefone_do_jid(jid: str) -> str | None:
    """
    Numero do JID so se for brasileiro completo (55 + DDD + numero, 12 ou 13
    digitos). Nao usa normalizar_telefone: ela acrescenta 55 em numeros de
    10/11 digitos (certo para o painel), mas o JID ja traz o DDI, entao um
    numero estrangeiro viraria o telefone brasileiro de OUTRA pessoa.
    """
    digitos = jid.split("@", 1)[0]
    if digitos.isdigit() and digitos.startswith("55") and len(digitos) in (12, 13):
        return digitos
    return None


def extrair_texto(message: dict | None) -> str | None:
    """Texto de 'conversation' ou 'extendedTextMessage.text'; vazio vira None."""
    if not message:
        return None
    texto = message.get("conversation")
    if not isinstance(texto, str):
        estendida = message.get("extendedTextMessage")
        texto = estendida.get("text") if isinstance(estendida, dict) else None
    if not isinstance(texto, str) or not texto.strip():
        return None
    return texto.strip()[:LIMITE_TEXTO]


def interpretar_webhook(payload: dict) -> MensagemRecebida | MensagemIgnorada:
    """Aplica as regras do webhook e diz se a mensagem deve ser tratada."""
    if payload.get("event") != EVENTO_MENSAGEM:
        return MensagemIgnorada("evento_ignorado")
    try:
        webhook = _Webhook.model_validate(payload)
    except ValidationError:
        return MensagemIgnorada("payload_invalido")

    chave = webhook.data.key
    if chave.fromMe:
        return MensagemIgnorada("enviada_pelo_bot")
    if chave.remoteJid.endswith("@g.us"):
        return MensagemIgnorada("grupo")
    if chave.remoteJid.endswith("@broadcast"):
        return MensagemIgnorada("status_ou_lista")

    jid = escolher_jid_telefone(chave)
    if jid is None:
        # Ex.: so veio identificador @lid (sem numero). Nunca adivinhar o telefone.
        return MensagemIgnorada("sem_telefone")
    telefone = telefone_do_jid(jid)
    if telefone is None:
        return MensagemIgnorada("telefone_invalido")

    texto = extrair_texto(webhook.data.message)
    if texto is not None:
        return MensagemRecebida(chave.id, telefone, "texto", texto)
    if webhook.data.messageType in TIPOS_MIDIA:
        return MensagemRecebida(chave.id, telefone, "midia")
    return MensagemIgnorada("tipo_nao_tratado")
