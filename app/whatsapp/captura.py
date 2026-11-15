"""
Rota TEMPORARIA de diagnostico (Etapa 4A): POST /webhook/captura.

Recebe o webhook da Evolution API e salva o JSON bruto em capturas/ para
descobrirmos o formato real do payload antes de escrever o schema.
Nao grava nada no banco. So e registrada no main.py se HABILITAR_CAPTURA=1.
"""

import json
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app import relogio
from app.config import config

router = APIRouter(prefix="/webhook", tags=["webhook (diagnostico)"])

PASTA_CAPTURAS = Path("capturas")  # fica no .gitignore
LIMITE_BYTES = 200 * 1024  # 200 KB
MAXIMO_CAPTURAS = 20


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


def salvar_captura(pasta: Path, dados: dict, agora: datetime) -> Path:
    """Grava o JSON em webhook_AAAAMMDD_HHMMSS_<n>.json sem sobrescrever outro arquivo."""
    pasta.mkdir(parents=True, exist_ok=True)
    prefixo = f"webhook_{agora:%Y%m%d_%H%M%S}"
    # Comeca DEPOIS do maior numero ja usado no mesmo segundo: reaproveitar um
    # numero apagado faria a captura nova parecer a mais antiga e ser removida.
    usados = [int(p.stem[-3:]) for p in pasta.glob(f"{prefixo}_[0-9][0-9][0-9].json")]
    n = max(usados, default=0) + 1
    while True:
        caminho = pasta / f"{prefixo}_{n:03d}.json"
        try:
            # modo "x": cria o arquivo e falha se ele ja existir (sem sobrescrever)
            with open(caminho, "x", encoding="utf-8") as arquivo:
                json.dump(dados, arquivo, ensure_ascii=False, indent=2)
            return caminho
        except FileExistsError:
            n += 1


def apagar_capturas_antigas(pasta: Path, maximo: int) -> None:
    """Mantem so as `maximo` capturas mais recentes (o nome ja ordena por data)."""
    arquivos = sorted(pasta.glob("webhook_*.json"))
    for antigo in arquivos[:-maximo]:
        antigo.unlink()


@router.post("/captura")
async def receber_captura(
    request: Request,
    apikey: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> dict:
    """Valida o token, salva o JSON recebido e responde 200 na hora."""
    esperado = config.webhook_token
    if not (token_valido(apikey, esperado) or token_valido(token, esperado)):
        raise HTTPException(status_code=401)

    corpo = await ler_corpo_limitado(request, LIMITE_BYTES)
    try:
        dados = json.loads(corpo)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=422, detail="JSON invalido")
    if not isinstance(dados, dict):
        raise HTTPException(status_code=422, detail="Esperado um objeto JSON")

    salvar_captura(PASTA_CAPTURAS, dados, relogio.agora_local())
    apagar_capturas_antigas(PASTA_CAPTURAS, MAXIMO_CAPTURAS)

    # So o nome do evento e as chaves de 1o nivel: nunca corpo, telefone ou nome
    evento = dados.get("event")
    evento_texto = evento if isinstance(evento, str) else type(evento).__name__
    print(f"[captura] event={evento_texto} chaves={sorted(dados.keys())}")
    return {"ok": True}
