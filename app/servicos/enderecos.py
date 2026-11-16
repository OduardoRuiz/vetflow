"""
Regras de negocio dos enderecos dos clientes. Sem exclusao: no maximo UM
endereco padrao por cliente (garantido pelo indice UNIQUE parcial do schema).
"""

from sqlalchemy.orm import Session

from app.erros import EnderecoNaoEncontrado
from app.models import Enderecos
from app.schemas import EnderecoAtualizacao, EnderecoEntrada
from app.servicos.clientes import obter_cliente


def _obter_endereco(db: Session, endereco_id: int, cliente_id: int | None) -> Enderecos:
    """Busca o endereco; se cliente_id foi informado, o endereco precisa ser dele"""
    query = db.query(Enderecos).filter(Enderecos.id == endereco_id)
    if cliente_id is not None:
        query = query.filter(Enderecos.cliente_id == cliente_id)
    endereco = query.first()
    if endereco is None:
        raise EnderecoNaoEncontrado()
    return endereco


def criar_endereco(db: Session, cliente_id: int, entrada: EnderecoEntrada) -> Enderecos:
    """Cria o endereco do cliente; o primeiro endereco vira padrao automaticamente"""
    obter_cliente(db, cliente_id)
    total = db.query(Enderecos).filter(Enderecos.cliente_id == cliente_id).count()
    endereco = Enderecos(cliente_id=cliente_id, padrao=1 if total == 0 else 0, **entrada.model_dump())
    db.add(endereco)
    db.commit()
    return endereco


def listar_enderecos(db: Session, cliente_id: int) -> list[Enderecos]:
    """Lista os enderecos do cliente, o padrao primeiro"""
    obter_cliente(db, cliente_id)
    return (
        db.query(Enderecos)
        .filter(Enderecos.cliente_id == cliente_id)
        .order_by(Enderecos.padrao.desc(), Enderecos.id)
        .all()
    )


def obter_endereco_padrao(db: Session, cliente_id: int) -> Enderecos | None:
    """Endereco padrao do cliente (o usado nas entregas pelo bot), ou None"""
    return (
        db.query(Enderecos)
        .filter(Enderecos.cliente_id == cliente_id, Enderecos.padrao == 1)
        .first()
    )


def atualizar_endereco(
    db: Session,
    endereco_id: int,
    dados: EnderecoAtualizacao,
    cliente_id: int | None = None,
) -> Enderecos:
    """Atualiza o endereco; se cliente_id foi informado e nao e o dono -> 404"""
    endereco = _obter_endereco(db, endereco_id, cliente_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(endereco, campo, valor)
    db.commit()
    return endereco


def definir_padrao(db: Session, endereco_id: int, cliente_id: int | None = None) -> Enderecos:
    """
    Marca o endereco como padrao do cliente: zera o padrao antigo com flush()
    e marca o novo na MESMA transacao (o UNIQUE parcial garante no maximo 1).
    """
    endereco = _obter_endereco(db, endereco_id, cliente_id)
    db.query(Enderecos).filter(
        Enderecos.cliente_id == endereco.cliente_id,
        Enderecos.padrao == 1,
    ).update({"padrao": 0})
    db.flush()
    endereco.padrao = 1
    db.commit()
    return endereco
