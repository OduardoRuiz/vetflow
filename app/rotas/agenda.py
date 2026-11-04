"""
Rotas do painel para a agenda: horarios livres, criar/consultar/listar
agendamentos, cancelar e mudar status — so o papel admin acessa.
Sem regra de negocio aqui: as rotas reutilizam servicos/agenda.py e so
traduzem o resultado. A origem e fixa "painel" e o relogio vem de
app/relogio.agora_local() (ponto unico, monkeypatchavel nos testes).
Erros de negocio viram status HTTP pelo handler global de main.py.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import relogio
from app.db import get_db
from app.dependencias import exigir_papel
from app.models import Usuarios
from app.schemas import (
    AgendamentoDetalhe,
    AgendamentoEntrada,
    HorarioLivre,
    MudarStatusEntrada,
)
from app.servicos.agenda import (
    atualizar_status_agendamento,
    cancelar_agendamento,
    criar_agendamento,
    listar_agendamentos,
    listar_horarios_livres,
    obter_agendamento_detalhe,
)

router = APIRouter(tags=["agenda"])

Admin = Annotated[Usuarios, Depends(exigir_papel("admin"))]


@router.get("/agenda/horarios", response_model=list[HorarioLivre])
def rota_horarios_livres(
    servico_id: int,
    data: date,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Horarios livres do servico na data (calculados pelo servico de agenda)"""
    return listar_horarios_livres(db, servico_id, data, relogio.agora_local())


@router.post("/agendamentos", response_model=AgendamentoDetalhe, status_code=201)
def rota_criar_agendamento(
    entrada: AgendamentoEntrada,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Cria um agendamento com origem fixa 'painel'"""
    agendamento = criar_agendamento(
        db,
        entrada.cliente_id,
        entrada.pet_id,
        entrada.servico_id,
        entrada.inicio,
        relogio.agora_local(),
        origem="painel",
        observacoes=entrada.observacoes,
    )
    return obter_agendamento_detalhe(db, agendamento.id)


@router.get("/agendamentos", response_model=list[AgendamentoDetalhe])
def rota_listar_agendamentos(
    data: date | None = None,
    profissional_id: int | None = None,
    status: Literal["agendado", "confirmado", "concluido", "cancelado", "faltou"] | None = None,
    limite: int = Query(default=100, ge=1, le=100),  # fora de 1..100 -> 422
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Lista agendamentos com filtros opcionais (data, profissional, status)"""
    return listar_agendamentos(db, data=data, profissional_id=profissional_id, status=status, limite=limite)


@router.get("/agendamentos/{agendamento_id}", response_model=AgendamentoDetalhe)
def rota_obter_agendamento(agendamento_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return obter_agendamento_detalhe(db, agendamento_id)


@router.post("/agendamentos/{agendamento_id}/cancelar", response_model=AgendamentoDetalhe)
def rota_cancelar_agendamento(agendamento_id: int, db: Session = Depends(get_db), admin: Admin = None):
    """Cancela pelo servico de cancelamento (o trigger libera os slots)"""
    agendamento = cancelar_agendamento(db, agendamento_id)
    return obter_agendamento_detalhe(db, agendamento.id)


@router.post("/agendamentos/{agendamento_id}/status", response_model=AgendamentoDetalhe)
def rota_mudar_status(
    agendamento_id: int,
    entrada: MudarStatusEntrada,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Muda o status seguindo as transicoes permitidas do servico"""
    agendamento = atualizar_status_agendamento(db, agendamento_id, entrada.status)
    return obter_agendamento_detalhe(db, agendamento.id)
