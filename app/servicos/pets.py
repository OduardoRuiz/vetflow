"""
Regras de negocio dos pets dos clientes. Sem exclusao: desativar/reativar.
Pet de outro cliente -> PetNaoEncontrado (nao revelamos que existe).
"""

from sqlalchemy.orm import Session

from app.erros import ClienteNaoEncontrado, PetNaoEncontrado
from app.models import Pets
from app.schemas import PetAtualizacao, PetEntrada
from app.servicos.clientes import obter_cliente


def _obter_pet_do_cliente(db: Session, pet_id: int, cliente_id: int) -> Pets:
    """Busca o pet garantindo que pertence ao cliente informado"""
    pet = db.query(Pets).filter(Pets.id == pet_id, Pets.cliente_id == cliente_id).first()
    if pet is None:
        raise PetNaoEncontrado()
    return pet


def criar_pet(db: Session, cliente_id: int, entrada: PetEntrada) -> Pets:
    """Cria o pet do cliente; o cliente precisa existir e estar ativo"""
    cliente = obter_cliente(db, cliente_id)
    if cliente.ativo != 1:
        raise ClienteNaoEncontrado("Cliente inativo nao pode receber pet novo.")
    pet = Pets(cliente_id=cliente_id, **entrada.model_dump())
    db.add(pet)
    db.commit()
    return pet


def listar_pets(db: Session, cliente_id: int, incluir_inativos: bool = False) -> list[Pets]:
    """Lista os pets do cliente (so ativos por padrao)"""
    obter_cliente(db, cliente_id)
    query = db.query(Pets).filter(Pets.cliente_id == cliente_id)
    if not incluir_inativos:
        query = query.filter(Pets.ativo == 1)
    return query.order_by(Pets.nome).all()


def obter_pet(db: Session, pet_id: int, cliente_id: int) -> Pets:
    """Devolve um pet do cliente"""
    return _obter_pet_do_cliente(db, pet_id, cliente_id)


def atualizar_pet(db: Session, pet_id: int, cliente_id: int, dados: PetAtualizacao) -> Pets:
    """Atualiza os dados do pet do cliente"""
    pet = _obter_pet_do_cliente(db, pet_id, cliente_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(pet, campo, valor)
    db.commit()
    return pet


def desativar_pet(db: Session, pet_id: int, cliente_id: int) -> Pets:
    """Desativa o pet (ativo=0); nao apagamos nada"""
    pet = _obter_pet_do_cliente(db, pet_id, cliente_id)
    pet.ativo = 0
    db.commit()
    return pet


def reativar_pet(db: Session, pet_id: int, cliente_id: int) -> Pets:
    """Reativa o pet (ativo=1)"""
    pet = _obter_pet_do_cliente(db, pet_id, cliente_id)
    pet.ativo = 1
    db.commit()
    return pet
