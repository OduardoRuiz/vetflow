"""
Rotas do painel para clientes (tutores), enderecos e pets — so o papel admin
acessa (exigir_papel("admin") em todas). Aqui nao existe regra de negocio:
cada rota chama um servico e devolve o resultado. Excecoes de negocio viram
status HTTP no handler registrado em main.py (ERROS_PARA_STATUS abaixo e o
unico lugar dessa traducao). A rota pega o relogio em relogio.agora_local() e passa "agora".
Sem DELETE em nenhuma rota.
"""

from app import relogio
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencias import exigir_papel
from app.models import Usuarios
from app.schemas import (
    ClienteAtualizacao,
    ClienteEntrada,
    ClienteSaida,
    EnderecoAtualizacao,
    EnderecoEntrada,
    EnderecoSaida,
    PetAtualizacao,
    PetEntrada,
    PetSaida,
)
from app.servicos import clientes as servico_clientes
from app.servicos import enderecos as servico_enderecos
from app.servicos import pets as servico_pets

# A traducao de excecao de negocio em status HTTP fica em app/erros_http.py
# (ERROS_PARA_STATUS + status_para), usada pelo handler registrado em main.py.

router = APIRouter(tags=["painel"])

# Dependencia de admin reutilizada em todas as rotas deste grupo
Admin = Annotated[Usuarios, Depends(exigir_papel("admin"))]


# ---------------- clientes ----------------

@router.post("/clientes", response_model=ClienteSaida, status_code=201)
def rota_criar_cliente(entrada: ClienteEntrada, db: Session = Depends(get_db), admin: Admin = None):
    """Cria um cliente (tutor); exige consentimiento=true (LGPD)"""
    return servico_clientes.criar_cliente(db, entrada, relogio.agora_local())


@router.get("/clientes", response_model=list[ClienteSaida])
def rota_listar_clientes(
    busca: str | None = None,
    incluir_inativos: bool = False,
    limite: int = 50,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Lista clientes (so ativos por padrao), com filtro opcional por nome ou telefone"""
    return servico_clientes.listar_clientes(db, busca=busca, incluir_inativos=incluir_inativos, limite=limite)


@router.get("/clientes/{cliente_id}", response_model=ClienteSaida)
def rota_obter_cliente(cliente_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_clientes.obter_cliente(db, cliente_id)


@router.patch("/clientes/{cliente_id}", response_model=ClienteSaida)
def rota_atualizar_cliente(
    cliente_id: int,
    dados: ClienteAtualizacao,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Atualiza nome/email/aceita_lembretes (sem telefone e sem consentimento)"""
    return servico_clientes.atualizar_cliente(db, cliente_id, dados)


@router.post("/clientes/{cliente_id}/desativar", response_model=ClienteSaida)
def rota_desativar_cliente(cliente_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_clientes.desativar_cliente(db, cliente_id)


@router.post("/clientes/{cliente_id}/reativar", response_model=ClienteSaida)
def rota_reativar_cliente(cliente_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_clientes.reativar_cliente(db, cliente_id)


# ---------------- enderecos ----------------

@router.post("/clientes/{cliente_id}/enderecos", response_model=EnderecoSaida, status_code=201)
def rota_criar_endereco(
    cliente_id: int,
    entrada: EnderecoEntrada,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Cria endereco do cliente; o primeiro vira padrao automaticamente"""
    return servico_enderecos.criar_endereco(db, cliente_id, entrada)


@router.get("/clientes/{cliente_id}/enderecos", response_model=list[EnderecoSaida])
def rota_listar_enderecos(cliente_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_enderecos.listar_enderecos(db, cliente_id)


@router.patch("/enderecos/{endereco_id}", response_model=EnderecoSaida)
def rota_atualizar_endereco(
    endereco_id: int,
    dados: EnderecoAtualizacao,
    cliente_id: int | None = Query(None),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Atualiza o endereco; se cliente_id for informado e nao for o dono -> 404"""
    return servico_enderecos.atualizar_endereco(db, endereco_id, dados, cliente_id=cliente_id)


@router.post("/enderecos/{endereco_id}/padrao", response_model=EnderecoSaida)
def rota_definir_padrao(
    endereco_id: int,
    cliente_id: int | None = Query(None),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Define o endereco como padrao do cliente (so pode existir um)"""
    return servico_enderecos.definir_padrao(db, endereco_id, cliente_id=cliente_id)


# ---------------- pets ----------------

@router.post("/clientes/{cliente_id}/pets", response_model=PetSaida, status_code=201)
def rota_criar_pet(
    cliente_id: int,
    entrada: PetEntrada,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_pets.criar_pet(db, cliente_id, entrada)


@router.get("/clientes/{cliente_id}/pets", response_model=list[PetSaida])
def rota_listar_pets(
    cliente_id: int,
    incluir_inativos: bool = False,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_pets.listar_pets(db, cliente_id, incluir_inativos=incluir_inativos)


@router.patch("/pets/{pet_id}", response_model=PetSaida)
def rota_atualizar_pet(
    pet_id: int,
    dados: PetAtualizacao,
    cliente_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    """Atualiza o pet; cliente_id e obrigatorio para garantir o dono"""
    return servico_pets.atualizar_pet(db, pet_id, cliente_id, dados)


@router.post("/pets/{pet_id}/desativar", response_model=PetSaida)
def rota_desativar_pet(
    pet_id: int,
    cliente_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_pets.desativar_pet(db, pet_id, cliente_id)


@router.post("/pets/{pet_id}/reativar", response_model=PetSaida)
def rota_reativar_pet(
    pet_id: int,
    cliente_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_pets.reativar_pet(db, pet_id, cliente_id)
