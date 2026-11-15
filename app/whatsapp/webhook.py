"""
Webhook da Evolution API: POST /webhook/evolution (Etapa 4B, modo "eco").

A rota so valida o token, le o JSON e responde 200 na hora. O trabalho
(interpretar, descartar repetida, gravar, responder) roda em segundo plano
(BackgroundTasks) com uma sessao de banco propria. Na Etapa 5 o "eco" sera
trocado pela IA; o resto do caminho fica igual.
"""

import json
import secrets

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request

from app import relogio
from app.config import config
from app.db import SessionLocal
from app.servicos.mensagens import registrar_entrada, registrar_saida
from app.whatsapp import cliente_evolution
from app.whatsapp.payload import MensagemIgnorada, MensagemRecebida, interpretar_webhook

router = APIRouter(prefix="/webhook", tags=["webhook"])

LIMITE_BYTES = 1024 * 1024  # 1 MB (fotos trazem miniatura no JSON; a midia em si nao vem)
RESPOSTA_MIDIA = "Por enquanto só entendo mensagens de texto 🙂"


def token_valido(recebido: str | None, esperado: str) -> bool:
    """Compara tokens em tempo constante; vazio nunca e valido."""
    if not recebido or not esperado:
        return False
    return secrets.compare_digest(recebido.encode("utf-8"), esperado.encode("utf-8"))


async def ler_corpo_limitado(request: Request, limite: int) -> bytes:
    """Le o corpo em pedacos e para com 413 assim que passar do limite."""
    corpo = bytearray()
    async for pedaco in request.stream():
        corpo.extend(pedaco)
        if len(corpo) > limite:
            raise HTTPException(status_code=413, detail="Corpo muito grande")
    return bytes(corpo)


def montar_resposta_eco(mensagem: MensagemRecebida) -> str:
    """Resposta temporaria da Etapa 4B: devolve o texto ou avisa que so entende texto."""
    if mensagem.tipo == "texto":
        return f"Eco: {mensagem.texto}"
    return RESPOSTA_MIDIA


def processar_webhook(payload: dict) -> None:
    """Roda em segundo plano: interpreta, grava a entrada, responde e grava a saida."""
    resultado = interpretar_webhook(payload)
    if isinstance(resultado, MensagemIgnorada):
        print(f"[webhook] ignorada: {resultado.motivo}")
        return

    with SessionLocal() as db:
        if not registrar_entrada(db, resultado.id_externo, resultado.telefone,
                                 resultado.texto, relogio.agora_local()):
            print("[webhook] ignorada: repetida")
            return
        resposta = montar_resposta_eco(resultado)
        try:
            cliente_evolution.enviar_texto(resultado.telefone, resposta)
        except cliente_evolution.ErroEnvioWhatsApp as erro:
            # A mensagem de erro nao tem telefone nem texto (ver cliente_evolution).
            print(f"[webhook] falha ao responder: {erro}")
            return
        registrar_saida(db, resultado.telefone, resposta, relogio.agora_local())
        print(f"[webhook] respondida ({resultado.tipo})")


@router.post("/evolution")
async def receber_webhook(
    request: Request,
    tarefas: BackgroundTasks,
    apikey: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> dict:
    """Valida o token (cabecalho apikey ou ?token=), agenda o processamento e responde 200."""
    esperado = config.webhook_token
    if not (token_valido(apikey, esperado) or token_valido(token, esperado)):
        raise HTTPException(status_code=401)

    corpo = await ler_corpo_limitado(request, LIMITE_BYTES)
    try:
        payload = json.loads(corpo)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=422, detail="JSON invalido")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Esperado um objeto JSON")

    tarefas.add_task(processar_webhook, payload)
    return {"ok": True}
