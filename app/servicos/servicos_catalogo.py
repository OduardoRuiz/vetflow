"""
Regras de negocio do catalogo de servicos. Sem DELETE: desativar/reativar.
Sem HTTP aqui.
"""

from sqlalchemy.orm import Session

from app.erros import ServicoNaoEncontrado
from app.models import Servicos
from app.schemas import ServicoAtualizacao, ServicoEntrada
from app.servicos.nomes import escolher_por_nome


def criar_servico(db: Session, entrada: ServicoEntrada) -> Servicos:
    """Cria um servico ativo no catalogo"""
    servico = Servicos(**entrada.model_dump())
    db.add(servico)
    db.commit()
    return servico


def obter_servico(db: Session, servico_id: int) -> Servicos:
    """Busca o servico pelo id; nao existe -> ServicoNaoEncontrado"""
    servico = db.query(Servicos).filter(Servicos.id == servico_id).first()
    if servico is None:
        raise ServicoNaoEncontrado(f"Servico {servico_id} nao encontrado.")
    return servico


def listar_servicos(db: Session, incluir_inativos: bool = False) -> list[Servicos]:
    """Lista os servicos (so ativos por padrao)"""
    query = db.query(Servicos)
    if not incluir_inativos:
        query = query.filter(Servicos.ativo == 1)
    return query.order_by(Servicos.nome).all()


def buscar_servico_por_nome(db: Session, nome: str) -> Servicos:
    """Servico ativo pelo nome digitado (regra em servicos/nomes.py); nenhum -> ServicoNaoEncontrado"""
    ativos = listar_servicos(db)
    servico = escolher_por_nome(ativos, nome, lambda s: s.nome)
    if servico is None:
        disponiveis = ", ".join(s.nome for s in ativos)
        raise ServicoNaoEncontrado(f"Servico '{nome}' nao encontrado. Servicos: {disponiveis}.")
    return servico


def atualizar_servico(db: Session, servico_id: int, dados: ServicoAtualizacao) -> Servicos:
    """Atualiza os campos enviados do servico"""
    servico = obter_servico(db, servico_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(servico, campo, valor)
    db.commit()
    return servico


def desativar_servico(db: Session, servico_id: int) -> Servicos:
    """Desativa o servico (ativo=0); nao apagamos nada"""
    servico = obter_servico(db, servico_id)
    servico.ativo = 0
    db.commit()
    return servico


def reativar_servico(db: Session, servico_id: int) -> Servicos:
    """Reativa o servico (ativo=1)"""
    servico = obter_servico(db, servico_id)
    servico.ativo = 1
    db.commit()
    return servico
