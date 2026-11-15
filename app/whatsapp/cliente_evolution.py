"""
Unico lugar que ENVIA mensagens pela Evolution API.

POST {EVOLUTION_API_URL}/message/sendText/{instancia} com o cabecalho
"apikey" e o corpo {"number", "text"} (conferido no codigo-fonte da
Evolution v2). Timeout de 10 s e no maximo 2 tentativas; erro 4xx nao e
repetido (repetir nao resolve). Nunca loga telefone, texto nem a resposta.
"""

import time
from urllib.parse import quote

import httpx

from app.config import config

TIMEOUT_SEGUNDOS = 10.0
TENTATIVAS = 2
PAUSA_ENTRE_TENTATIVAS = 1.0  # segundos


class ErroEnvioWhatsApp(Exception):
    """Levantada quando a Evolution nao aceitou a mensagem depois das tentativas."""


def url_envio_texto() -> str:
    """Monta a URL do sendText da instancia configurada no .env."""
    base = config.evolution_api_url.rstrip("/")
    instancia = quote(config.evolution_instancia_nome, safe="")
    return f"{base}/message/sendText/{instancia}"


def enviar_texto(
    telefone: str,
    texto: str,
    *,
    transporte: httpx.BaseTransport | None = None,
    pausa: float = PAUSA_ENTRE_TENTATIVAS,
) -> None:
    """Envia `texto` para `telefone` (so digitos, com 55). Falha -> ErroEnvioWhatsApp."""
    ultimo_erro = ""
    with httpx.Client(transport=transporte, timeout=TIMEOUT_SEGUNDOS) as cliente:
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                resposta = cliente.post(
                    url_envio_texto(),
                    json={"number": telefone, "text": texto},
                    headers={"apikey": config.evolution_api_key},
                )
            except httpx.TransportError as erro:  # timeout, conexao recusada, DNS...
                ultimo_erro = type(erro).__name__
            else:
                if resposta.is_success:
                    return
                if resposta.status_code < 500:
                    raise ErroEnvioWhatsApp(f"Evolution recusou o envio: HTTP {resposta.status_code}")
                ultimo_erro = f"HTTP {resposta.status_code}"
            if tentativa < TENTATIVAS:
                time.sleep(pausa)
    raise ErroEnvioWhatsApp(f"Falha no envio apos {TENTATIVAS} tentativas: {ultimo_erro}")
