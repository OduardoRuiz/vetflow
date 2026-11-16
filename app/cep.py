"""
Consulta de CEP na BrasilAPI: GET {CEP_API_URL}/{cep}, sem chave (conferido
na documentacao: https://brasilapi.com.br/docs#tag/CEP). So o CEP sai do
sistema. QUALQUER falha (CEP nao encontrado, API fora, resposta estranha)
devolve None: quem chama pede o endereco completo ao tutor, sem explicar.
Nunca loga o CEP nem a resposta.
"""

import re

import httpx
from pydantic import BaseModel, Field

from app.config import config

TIMEOUT_SEGUNDOS = 5.0


class EnderecoDoCep(BaseModel):
    """O que a BrasilAPI devolve, ja com os nomes do projeto."""

    cep: str
    rua: str | None = None  # CEP geral de cidade pequena vem sem rua
    bairro: str | None = None
    cidade: str = Field(min_length=1)
    uf: str = Field(pattern=r"^[A-Z]{2}$")


def limpar_cep(texto: str | None) -> str | None:
    """So os 8 digitos do CEP ("01216-011" -> "01216011"); formato invalido -> None."""
    digitos = re.sub(r"\D", "", texto or "")
    return digitos if len(digitos) == 8 else None


def consultar_cep(cep: str | None, *, transporte: httpx.BaseTransport | None = None) -> EnderecoDoCep | None:
    """Rua, bairro, cidade e UF do CEP; None se nao der (o motivo nao importa ao tutor)."""
    limpo = limpar_cep(cep)
    if limpo is None:
        return None
    url = f"{config.cep_api_url.rstrip('/')}/{limpo}"
    try:
        with httpx.Client(transport=transporte, timeout=TIMEOUT_SEGUNDOS) as cliente:
            resposta = cliente.get(url)
        if not resposta.is_success:
            return None
        dados = resposta.json()
        return EnderecoDoCep(cep=limpo, rua=dados.get("street") or None, bairro=dados.get("neighborhood") or None,
                             cidade=dados.get("city") or "", uf=dados.get("state") or "")
    except (httpx.HTTPError, ValueError, AttributeError):  # ValueError cobre JSON e Pydantic invalidos
        return None
