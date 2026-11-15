"""
Aplicacao principal do VetFlow
Este arquivo cria o app FastAPI e registra as rotas.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.config import config
from app.db import engine, Base
from app.erros import ErroDeNegocio
from app.erros_http import status_para
from app.init_db import init_db
from app.rotas import agenda as rotas_agenda
from app.rotas import auth
from app.rotas import catalogo as rotas_catalogo
from app.rotas import clientes as rotas_clientes
from app.whatsapp import captura


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gerencia o ciclo de vida da aplicacao.
    Inicializa o banco de dados ao inicio.
    """
    init_db()
    yield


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

# Rota temporaria de diagnostico do webhook (Etapa 4A): so com HABILITAR_CAPTURA=1
if config.habilitar_captura:
    app.include_router(captura.router)


@app.exception_handler(ErroDeNegocio)
async def tratar_erro_de_negocio(request: Request, exc: ErroDeNegocio):
    """
    Unico lugar que traduz excecao de negocio em status HTTP.
    O mapeamento excecao -> status fica em app/erros_http.py (status_para).
    """
    return JSONResponse(status_code=status_para(exc), content={"detail": str(exc)})


# Rota minima para verificar se a aplicacao esta funcionando
@app.get("/saude")
def check_saude():
    """
    Endpoint para verificar se a aplicacao esta funcionando.
    Retorna um status simples.
    """
    return {"status": "ok"}
