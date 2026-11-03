"""
Aplicacao principal do VetFlow
Este arquivo cria o app FastAPI e registra as rotas.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.db import engine, Base
from app.init_db import init_db
from app.rotas import auth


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


# Rota minima para verificar se a aplicacao esta funcionando
@app.get("/saude")
def check_saude():
    """
    Endpoint para verificar se a aplicacao esta funcionando.
    Retorna um status simples.
    """
    return {"status": "ok"}
