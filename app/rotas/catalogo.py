"""
Rotas do painel para o catalogo: servicos, profissionais, vinculo
profissional-servico, expediente e bloqueios — so o papel admin acessa.
Sem regra de negocio aqui: cada rota chama um servico; erros de negocio
viram status HTTP pelo handler global de main.py (status_para).
Servicos e profissionais nao tem DELETE (desativar/reativar); expediente e
bloqueios tem exclusao real (DELETE).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencias import exigir_papel
from app.models import Usuarios
from app.schemas import (
    BloqueioEntrada,
    BloqueioSaida,
    ExpedienteEntrada,
    ExpedienteSaida,
    ProfissionalAtualizacao,
    ProfissionalEntrada,
    ProfissionalSaida,
    ServicoAtualizacao,
    ServicoEntrada,
    ServicoSaida,
    VinculoEntrada,
    VinculoSaida,
)
from app.servicos import bloqueios as servico_bloqueios
from app.servicos import expediente as servico_expediente
from app.servicos import profissionais as servico_profissionais
from app.servicos import servicos_catalogo as servico_catalogo

router = APIRouter(tags=["catalogo"])

Admin = Annotated[Usuarios, Depends(exigir_papel("admin"))]


# ---------------- servicos ----------------

@router.post("/servicos", response_model=ServicoSaida, status_code=201)
def rota_criar_servico(entrada: ServicoEntrada, db: Session = Depends(get_db), admin: Admin = None):
    return servico_catalogo.criar_servico(db, entrada)


@router.get("/servicos", response_model=list[ServicoSaida])
def rota_listar_servicos(incluir_inativos: bool = False, db: Session = Depends(get_db), admin: Admin = None):
    return servico_catalogo.listar_servicos(db, incluir_inativos=incluir_inativos)


@router.get("/servicos/{servico_id}", response_model=ServicoSaida)
def rota_obter_servico(servico_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_catalogo.obter_servico(db, servico_id)


@router.patch("/servicos/{servico_id}", response_model=ServicoSaida)
def rota_atualizar_servico(
    servico_id: int, dados: ServicoAtualizacao, db: Session = Depends(get_db), admin: Admin = None
):
    return servico_catalogo.atualizar_servico(db, servico_id, dados)


@router.post("/servicos/{servico_id}/desativar", response_model=ServicoSaida)
def rota_desativar_servico(servico_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_catalogo.desativar_servico(db, servico_id)


@router.post("/servicos/{servico_id}/reativar", response_model=ServicoSaida)
def rota_reativar_servico(servico_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_catalogo.reativar_servico(db, servico_id)


# ---------------- profissionais ----------------

@router.post("/profissionais", response_model=ProfissionalSaida, status_code=201)
def rota_criar_profissional(entrada: ProfissionalEntrada, db: Session = Depends(get_db), admin: Admin = None):
    return servico_profissionais.criar_profissional(db, entrada)


@router.get("/profissionais", response_model=list[ProfissionalSaida])
def rota_listar_profissionais(incluir_inativos: bool = False, db: Session = Depends(get_db), admin: Admin = None):
    return servico_profissionais.listar_profissionais(db, incluir_inativos=incluir_inativos)


@router.get("/profissionais/{profissional_id}", response_model=ProfissionalSaida)
def rota_obter_profissional(profissional_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_profissionais.obter_profissional(db, profissional_id)


@router.patch("/profissionais/{profissional_id}", response_model=ProfissionalSaida)
def rota_atualizar_profissional(
    profissional_id: int, dados: ProfissionalAtualizacao, db: Session = Depends(get_db), admin: Admin = None
):
    return servico_profissionais.atualizar_profissional(db, profissional_id, dados)


@router.post("/profissionais/{profissional_id}/desativar", response_model=ProfissionalSaida)
def rota_desativar_profissional(profissional_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_profissionais.desativar_profissional(db, profissional_id)


@router.post("/profissionais/{profissional_id}/reativar", response_model=ProfissionalSaida)
def rota_reativar_profissional(profissional_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_profissionais.reativar_profissional(db, profissional_id)


# ---------------- vinculo profissional-servico ----------------

@router.get("/profissionais/{profissional_id}/servicos", response_model=list[ServicoSaida])
def rota_listar_servicos_do_profissional(
    profissional_id: int, db: Session = Depends(get_db), admin: Admin = None
):
    return servico_profissionais.listar_servicos_do_profissional(db, profissional_id)


@router.post("/profissionais/{profissional_id}/servicos", response_model=VinculoSaida, status_code=201)
def rota_adicionar_servico(
    profissional_id: int, entrada: VinculoEntrada, db: Session = Depends(get_db), admin: Admin = None
):
    return servico_profissionais.adicionar_servico(db, profissional_id, entrada.servico_id)


@router.delete("/profissionais/{profissional_id}/servicos/{servico_id}", status_code=204)
def rota_remover_servico(
    profissional_id: int, servico_id: int, db: Session = Depends(get_db), admin: Admin = None
):
    servico_profissionais.remover_servico(db, profissional_id, servico_id)
    return None


# ---------------- expediente ----------------

@router.get("/profissionais/{profissional_id}/expediente", response_model=list[ExpedienteSaida])
def rota_listar_expediente(profissional_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_expediente.listar_expediente(db, profissional_id)


@router.post("/profissionais/{profissional_id}/expediente", response_model=ExpedienteSaida, status_code=201)
def rota_criar_expediente(
    profissional_id: int, entrada: ExpedienteEntrada, db: Session = Depends(get_db), admin: Admin = None
):
    return servico_expediente.criar_expediente(db, profissional_id, entrada)


@router.delete("/expediente/{expediente_id}", status_code=204)
def rota_remover_expediente(expediente_id: int, db: Session = Depends(get_db), admin: Admin = None):
    servico_expediente.remover_expediente(db, expediente_id)
    return None


# ---------------- bloqueios ----------------

@router.get("/bloqueios", response_model=list[BloqueioSaida])
def rota_listar_bloqueios(
    profissional_id: int | None = Query(None),
    a_partir_de: date | None = Query(None),  # tipo date: valor invalido -> 422 automatico
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_bloqueios.listar_bloqueios(
        db,
        profissional_id=profissional_id,
        a_partir_de=a_partir_de.isoformat() if a_partir_de else None,
    )


@router.post("/bloqueios", response_model=BloqueioSaida, status_code=201)
def rota_criar_bloqueio(entrada: BloqueioEntrada, db: Session = Depends(get_db), admin: Admin = None):
    """Cria bloqueio; a resposta traz agendamentos_afetados (nada e cancelado)"""
    return servico_bloqueios.criar_bloqueio(db, entrada)


@router.delete("/bloqueios/{bloqueio_id}", status_code=204)
def rota_remover_bloqueio(bloqueio_id: int, db: Session = Depends(get_db), admin: Admin = None):
    servico_bloqueios.remover_bloqueio(db, bloqueio_id)
    return None
