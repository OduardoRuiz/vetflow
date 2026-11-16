"""
Unico lugar que conversa com o LLM (Mistral pela API; formato OpenAI de chat).

conversar(mensagens, ferramentas) manda o historico e a lista de ferramentas
e devolve o texto da resposta OU as ferramentas que o modelo quer chamar.
Timeout, no maximo 2 tentativas (so em 429/5xx/rede) e nada de log com o
conteudo das mensagens.
"""

import json
import time
from dataclasses import dataclass, field

import httpx

from app.config import config

TIMEOUT_SEGUNDOS = 30.0
TENTATIVAS = 2
PAUSA_ENTRE_TENTATIVAS = 2.0
TEMPERATURA = 0.2  # baixa: respostas mais previsiveis


class ErroLLM(Exception):
    """Levantada quando o LLM nao respondeu ou respondeu num formato inesperado."""


@dataclass(frozen=True)
class ChamadaFerramenta:
    """Pedido do modelo para rodar uma ferramenta; `argumentos` ainda NAO validados."""
    id: str
    nome: str
    argumentos: dict


@dataclass(frozen=True)
class RespostaLLM:
    """Resposta do modelo: texto e/ou chamadas de ferramenta."""
    texto: str | None
    chamadas: list[ChamadaFerramenta] = field(default_factory=list)
    mensagem_assistente: dict = field(default_factory=dict)  # para devolver no historico


def _ler_argumentos(bruto) -> dict:
    """Os argumentos vem como texto JSON (ou ja como dict); invalido vira {} (a validacao recusa)."""
    if isinstance(bruto, dict):
        return bruto
    if isinstance(bruto, str):
        try:
            valor = json.loads(bruto)
        except json.JSONDecodeError:
            return {}
        return valor if isinstance(valor, dict) else {}
    return {}


def interpretar_resposta(corpo: dict) -> RespostaLLM:
    """Converte o JSON da API em RespostaLLM; formato inesperado -> ErroLLM."""
    try:
        mensagem = corpo["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise ErroLLM("Resposta do LLM sem 'choices[0].message'")
    if not isinstance(mensagem, dict):
        raise ErroLLM("Resposta do LLM com 'message' invalida")

    chamadas = []
    for item in mensagem.get("tool_calls") or []:
        funcao = item.get("function") if isinstance(item, dict) else None
        if not isinstance(funcao, dict) or not funcao.get("name") or not item.get("id"):
            raise ErroLLM("Chamada de ferramenta sem id ou nome")
        chamadas.append(ChamadaFerramenta(item["id"], funcao["name"], _ler_argumentos(funcao.get("arguments"))))

    texto = mensagem.get("content")
    texto = texto.strip() if isinstance(texto, str) and texto.strip() else None
    assistente = {"role": "assistant", "content": mensagem.get("content") or ""}
    if mensagem.get("tool_calls"):
        assistente["tool_calls"] = mensagem["tool_calls"]
    return RespostaLLM(texto, chamadas, assistente)


def conversar(
    mensagens: list[dict],
    ferramentas: list[dict],
    *,
    transporte: httpx.BaseTransport | None = None,
    pausa: float = PAUSA_ENTRE_TENTATIVAS,
    forcar_ferramenta: bool = False,
) -> RespostaLLM:
    """
    Chama POST {LLM_URL}/chat/completions e devolve a resposta interpretada.
    forcar_ferramenta=True obriga o modelo a chamar alguma ferramenta
    (tool_choice "any"), usado depois que a trava barrou um texto.
    """
    url = f"{config.llm_url.rstrip('/')}/chat/completions"
    corpo = {
        "model": config.llm_modelo,
        "messages": mensagens,
        "temperature": TEMPERATURA,
    }
    if ferramentas:
        corpo["tools"] = ferramentas
        corpo["tool_choice"] = "any" if forcar_ferramenta else "auto"
    cabecalhos = {"Authorization": f"Bearer {config.mistral_api_key}"} if config.mistral_api_key else {}

    ultimo_erro = ""
    with httpx.Client(transport=transporte, timeout=TIMEOUT_SEGUNDOS) as cliente:
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                resposta = cliente.post(url, json=corpo, headers=cabecalhos)
            except httpx.TransportError as erro:
                ultimo_erro = type(erro).__name__
            else:
                if resposta.is_success:
                    try:
                        return interpretar_resposta(resposta.json())
                    except json.JSONDecodeError:
                        raise ErroLLM("Resposta do LLM nao e JSON")
                if resposta.status_code != 429 and resposta.status_code < 500:
                    raise ErroLLM(f"LLM recusou a chamada: HTTP {resposta.status_code}")
                ultimo_erro = f"HTTP {resposta.status_code}"
            if tentativa < TENTATIVAS:
                time.sleep(pausa)
    raise ErroLLM(f"LLM falhou apos {TENTATIVAS} tentativas: {ultimo_erro}")
