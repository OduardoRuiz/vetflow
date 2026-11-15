"""
Regras de negocio de clientes (tutores): normalizacao de telefone,
consentimento LGPD e ativar/desativar. Sem HTTP aqui.
"""

from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.erros import (
    ClienteNaoEncontrado,
    ConsentimentoObrigatorio,
    TelefoneInvalido,
    TelefoneJaCadastrado,
)
from app.constantes import FORMATO_DATA_HORA
from app.models import Clientes
from app.schemas import ClienteAtualizacao, ClienteEntrada

LIMITE_LISTAGEM = 50


def normalizar_telefone(telefone: str) -> str:
    """
    Funcao pura: devolve o telefone so com digitos e DDI 55.
    - 10 ou 11 digitos -> acrescenta "55";
    - 12 ou 13 digitos comecando em "55" -> mantem;
    - qualquer outro caso -> TelefoneInvalido.
    """
    digitos = "".join(c for c in telefone if c.isdigit())
    if len(digitos) in (10, 11):
        return "55" + digitos
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        return digitos
    raise TelefoneInvalido()


def criar_cliente(db: Session, entrada: ClienteEntrada, agora: datetime) -> Clientes:
    """
    Cria um cliente. Exige consentimento LGPD (grava a data/hora de `agora`
    em consentimento_lgpd_em). Telefone duplicado -> TelefoneJaCadastrado,
    verificado antes E capturando IntegrityError (UNIQUE) como garantia final.
    """
    if not entrada.consentimento:
        raise ConsentimentoObrigatorio()
    telefone = normalizar_telefone(entrada.telefone)
    if db.query(Clientes).filter(Clientes.telefone == telefone).first() is not None:
        raise TelefoneJaCadastrado()
    cliente = Clientes(
        nome=entrada.nome,
        telefone=telefone,
        email=entrada.email,
        consentimento_lgpd_em=agora.strftime(FORMATO_DATA_HORA),
    )
    db.add(cliente)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise TelefoneJaCadastrado()
    return cliente


def buscar_cliente_por_telefone(db: Session, telefone: str) -> Clientes | None:
    """Cliente com esse telefone (ja normalizado), ou None se nao houver"""
    return db.query(Clientes).filter(Clientes.telefone == telefone).first()


def obter_cliente(db: Session, cliente_id: int) -> Clientes:
    """Busca o cliente pelo id; nao existe -> ClienteNaoEncontrado"""
    cliente = db.query(Clientes).filter(Clientes.id == cliente_id).first()
    if cliente is None:
        raise ClienteNaoEncontrado(f"Cliente {cliente_id} nao encontrado.")
    return cliente


def listar_clientes(
    db: Session,
    busca: str | None = None,
    incluir_inativos: bool = False,
    limite: int = LIMITE_LISTAGEM,
) -> list[Clientes]:
    """Lista clientes (so ativos por padrao), com filtro opcional por nome ou telefone"""
    query = db.query(Clientes)
    if not incluir_inativos:
        query = query.filter(Clientes.ativo == 1)
    if busca:
        termo = f"%{busca}%"
        query = query.filter(or_(Clientes.nome.ilike(termo), Clientes.telefone.ilike(termo)))
    return query.order_by(Clientes.nome).limit(min(limite, LIMITE_LISTAGEM)).all()


def atualizar_cliente(db: Session, cliente_id: int, dados: ClienteAtualizacao) -> Clientes:
    """Atualiza nome/email/aceita_lembretes (sem telefone e sem consentimento)"""
    cliente = obter_cliente(db, cliente_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(cliente, campo, valor)
    db.commit()
    return cliente


def desativar_cliente(db: Session, cliente_id: int) -> Clientes:
    """Desativa o cliente (ativo=0); nao apagamos nada"""
    cliente = obter_cliente(db, cliente_id)
    cliente.ativo = 0
    db.commit()
    return cliente


def reativar_cliente(db: Session, cliente_id: int) -> Clientes:
    """Reativa o cliente (ativo=1)"""
    cliente = obter_cliente(db, cliente_id)
    cliente.ativo = 1
    db.commit()
    return cliente
