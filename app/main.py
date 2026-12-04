"""
Aplicacao principal do VetFlow
Este arquivo cria o app FastAPI, registra as rotas, liga o agendador da
recompra e serve o painel (static/) em /painel.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.agendador import criar_agendador
from app.config import config
from app.erros import ErroDeNegocio
from app.erros_http import status_para
from app.init_db import init_db
from app.rotas import agenda as rotas_agenda
from app.rotas import auth
from app.rotas import catalogo as rotas_catalogo
from app.rotas import clientes as rotas_clientes
from app.rotas import atendimento as rotas_atendimento
from app.rotas import loja as rotas_loja
from app.whatsapp import webhook

PASTA_PAINEL = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gerencia o ciclo de vida da aplicacao: inicializa o banco e, se ligado
    (AGENDADOR_ATIVO), a rotina diaria da recompra.
    """
    init_db()
    agendador = criar_agendador() if config.agendador_ativo else None
    if agendador is not None:
        agendador.start()
    yield
    if agendador is not None:
        agendador.shutdown(wait=False)


# Cria a aplicacao FastAPI
app = FastAPI(
    title="VetFlow API",
    description="Assistente de WhatsApp para clinicas veterinarias e pet shops",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


# Registra as rotas do painel
app.include_router(auth.router)
app.include_router(rotas_clientes.router)
app.include_router(rotas_catalogo.router)
app.include_router(rotas_agenda.router)
app.include_router(rotas_loja.router)
app.include_router(rotas_atendimento.router)

# Webhook da Evolution API (WhatsApp)
app.include_router(webhook.router)

# Painel visual (HTML + JS + CSS do Tailwind ja compilado)
app.mount("/painel", StaticFiles(directory=PASTA_PAINEL, html=True), name="painel")


@app.exception_handler(ErroDeNegocio)
async def tratar_erro_de_negocio(request: Request, exc: ErroDeNegocio):
    """
    Unico lugar que traduz excecao de negocio em status HTTP.
    O mapeamento excecao -> status fica em app/erros_http.py (status_para).
    """
    return JSONResponse(status_code=status_para(exc), content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
def raiz():
    """A raiz leva direto ao painel."""
    return RedirectResponse("/painel/")


# Rota minima para verificar se a aplicacao esta funcionando
@app.get("/saude")
def check_saude():
    """
    Endpoint para verificar se a aplicacao esta funcionando.
    Retorna um status simples.
    """
    return {"status": "ok"}
