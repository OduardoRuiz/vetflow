"""
Regras de negocio dos profissionais e do vinculo profissional-servico.
Sem DELETE de profissional: desativar/reativar. O vinculo pode ser removido,
mas nao se ainda tiver agendamentos ativos (VinculoEmUso).
"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.erros import (
    ProfissionalNaoEncontrado,
    ServicoNaoEncontrado,
    VinculoEmUso,
    VinculoJaExiste,
    VinculoNaoEncontrado,
)
from app.models import Agendamentos, ProfissionalServicos, Profissionais, Servicos
from app.schemas import ProfissionalAtualizacao, ProfissionalEntrada
from app.servicos.servicos_catalogo import obter_servico


def criar_profissional(db: Session, entrada: ProfissionalEntrada) -> Profissionais:
    """Cria um profissional ativo"""
    profissional = Profissionais(**entrada.model_dump())
    db.add(profissional)
    db.commit()
    return profissional


def obter_profissional(db: Session, profissional_id: int, exigir_ativo: bool = False) -> Profissionais:
    """Busca o profissional; nao existe (ou inativo, se exigido) -> ProfissionalNaoEncontrado"""
    profissional = db.query(Profissionais).filter(Profissionais.id == profissional_id).first()
    if profissional is None or (exigir_ativo and profissional.ativo != 1):
        raise ProfissionalNaoEncontrado(f"Profissional {profissional_id} nao encontrado ou inativo.")
    return profissional


def listar_profissionais(db: Session, incluir_inativos: bool = False) -> list[Profissionais]:
    """Lista os profissionais (so ativos por padrao)"""
    query = db.query(Profissionais)
    if not incluir_inativos:
        query = query.filter(Profissionais.ativo == 1)
    return query.order_by(Profissionais.nome).all()


def atualizar_profissional(
    db: Session, profissional_id: int, dados: ProfissionalAtualizacao
) -> Profissionais:
    """Atualiza os campos enviados do profissional"""
    profissional = obter_profissional(db, profissional_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(profissional, campo, valor)
    db.commit()
    return profissional


def desativar_profissional(db: Session, profissional_id: int) -> Profissionais:
    """Desativa o profissional (ativo=0); nao apagamos nada"""
    profissional = obter_profissional(db, profissional_id)
    profissional.ativo = 0
    db.commit()
    return profissional


def reativar_profissional(db: Session, profissional_id: int) -> Profissionais:
    """Reativa o profissional (ativo=1)"""
    profissional = obter_profissional(db, profissional_id)
    profissional.ativo = 1
    db.commit()
    return profissional


def adicionar_servico(db: Session, profissional_id: int, servico_id: int) -> ProfissionalServicos:
    """
    Vincula o profissional ao servico. Ambos precisam existir e estar ativos.
    Repetido -> VinculoJaExiste (verificado antes E com IntegrityError como
    garantia final, por causa da PK composta).
    """
    obter_profissional(db, profissional_id, exigir_ativo=True)
    servico = obter_servico(db, servico_id)
    if servico.ativo != 1:
        raise ServicoNaoEncontrado(f"Servico {servico_id} nao encontrado ou inativo.")
    if (
        db.query(ProfissionalServicos)
        .filter(
            ProfissionalServicos.profissional_id == profissional_id,
            ProfissionalServicos.servico_id == servico_id,
        )
        .first()
        is not None
    ):
        raise VinculoJaExiste()
    vinculo = ProfissionalServicos(profissional_id=profissional_id, servico_id=servico_id)
    db.add(vinculo)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise VinculoJaExiste()
    return vinculo


def remover_servico(db: Session, profissional_id: int, servico_id: int) -> None:
    """
    Remove o vinculo. Se houver QUALQUER agendamento desse par no historico
    -> VinculoEmUso (verificado antes E capturando IntegrityError da FK de
    agendamentos como garantia final).
    """
    vinculo = (
        db.query(ProfissionalServicos)
        .filter(
            ProfissionalServicos.profissional_id == profissional_id,
            ProfissionalServicos.servico_id == servico_id,
        )
        .first()
    )
    if vinculo is None:
        raise VinculoNaoEncontrado()
    em_uso = (
        db.query(Agendamentos)
        .filter(
            Agendamentos.profissional_id == profissional_id,
            Agendamentos.servico_id == servico_id,
        )
        .count()
    )
    if em_uso > 0:
        raise VinculoEmUso()
    try:
        db.delete(vinculo)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise VinculoEmUso()


def listar_servicos_do_profissional(db: Session, profissional_id: int) -> list[Servicos]:
    """Lista os servicos que o profissional faz"""
    obter_profissional(db, profissional_id)
    return (
        db.query(Servicos)
        .join(ProfissionalServicos, ProfissionalServicos.servico_id == Servicos.id)
        .filter(ProfissionalServicos.profissional_id == profissional_id)
        .order_by(Servicos.nome)
        .all()
    )
