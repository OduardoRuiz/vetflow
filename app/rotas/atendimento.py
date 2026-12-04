"""
Rotas do painel para o transbordo: conversas do WhatsApp esperando um atendente
e o botao "devolver ao bot". So o papel admin acessa (como o resto do painel).
Sem regra de negocio aqui: cada rota chama app/servicos/conversas.py.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import relogio
from app.db import get_db
from app.dependencias import exigir_papel
from app.models import Usuarios
from app.schemas import AtendimentoAguardando
from app.servicos import conversas as servico_conversas

router = APIRouter(tags=["atendimento"])

Admin = Annotated[Usuarios, Depends(exigir_papel("admin"))]


@router.get("/atendimentos", response_model=list[AtendimentoAguardando])
def rota_listar_atendimentos(db: Session = Depends(get_db), admin: Admin = None):
    return servico_conversas.listar_aguardando_atendente(db, relogio.agora_local())


@router.post("/atendimentos/{conversa_id}/devolver", status_code=204)
def rota_devolver_ao_bot(conversa_id: int, db: Session = Depends(get_db), admin: Admin = None):
    servico_conversas.devolver_ao_bot(db, conversa_id, relogio.agora_local())
