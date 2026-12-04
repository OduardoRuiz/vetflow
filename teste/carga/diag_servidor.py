"""
Sobe o app de teste (uvicorn, 1 worker) com um diagnóstico para o erro HTTP 400 da Mistral.

Quando a Mistral devolve 400, este arquivo refaz a chamada UMA vez só para guardar o motivo
e a sequência de papéis (user/assistant/tool) num arquivo .jsonl (caminho em DIAG_LOG).
É chamado pelo estresse.py; não precisa rodar sozinho. O código do app NÃO é alterado:
o diagnóstico só "embrulha" a função llm.conversar dentro deste processo de teste.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import httpx  # noqa: E402

from app.config import config  # noqa: E402
from app.ia import llm  # noqa: E402

original = llm.conversar
arquivo = open(os.environ["DIAG_LOG"], "a", encoding="utf-8")


def curto(msg: dict) -> dict:
    """Corta textos longos para o diagnóstico ficar pequeno."""
    return {k: (v[:300] if isinstance(v, str) else v) for k, v in msg.items()}


def com_diagnostico(mensagens, ferramentas, **kw):
    """Chama a IA de verdade; se der HTTP 400, anota o motivo e a sequência de papéis."""
    try:
        return original(mensagens, ferramentas, **kw)
    except llm.ErroLLM as erro:
        if "HTTP 400" in str(erro):
            corpo = {"model": config.llm_modelo, "messages": mensagens, "temperature": llm.TEMPERATURA}
            if ferramentas:
                corpo["tools"] = ferramentas
                corpo["tool_choice"] = "any" if kw.get("forcar_ferramenta") else "auto"
            cab = {"Authorization": f"Bearer {config.mistral_api_key}"} if config.mistral_api_key else {}
            r = httpx.post(config.llm_url.rstrip("/") + "/chat/completions", json=corpo, headers=cab, timeout=30)
            arquivo.write(json.dumps({
                "status_refeito": r.status_code, "resposta_mistral": r.text[:600],
                "forcar_ferramenta": bool(kw.get("forcar_ferramenta")),
                "papeis": [m["role"] for m in mensagens],
                "ultimas_3": [curto(m) for m in mensagens[-3:]],
            }, ensure_ascii=False) + "\n")
            arquivo.flush()
        raise


llm.conversar = com_diagnostico
import uvicorn  # noqa: E402

uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ.get("PORTA_APP", "8002")), log_level="warning")
