"""
Regras de negocio dos bloqueios (folgas, feriados, manutencao).
Ao criar um bloqueio NAO cancelamos nada: calculamos aqui os agendamentos
afetados (status agendado/confirmado que se sobrepoem) e devolvemos na
resposta. profissional_id NULL = loja inteira.
"""

from sqlalchemy.orm import Session

from app.erros import BloqueioInvalido, BloqueioNaoEncontrado
from app.models import Agendamentos, Bloqueios
from app.schemas import BloqueioEntrada, BloqueioSaida
from app.servicos.profissionais import obter_profissional


def _agendamentos_afetados(db: Session, bloqueio: Bloqueios) -> list[int]:
    """
    IDs dos agendamentos agendado/confirmado que se sobrepoem ao bloqueio.
    Se o bloqueio tem profissional_id, filtra por ele. Um bloqueio que apenas
    toca o agendamento (fim == inicio) NAO conta.
    """
    query = db.query(Agendamentos.id).filter(
        Agendamentos.status.in_(("agendado", "confirmado")),
        Agendamentos.data_hora_inicio < bloqueio.data_hora_fim,
        Agendamentos.data_hora_fim > bloqueio.data_hora_inicio,
    )
    if bloqueio.profissional_id is not None:
        query = query.filter(Agendamentos.profissional_id == bloqueio.profissional_id)
    return sorted(linha[0] for linha in query.all())


def criar_bloqueio(db: Session, entrada: BloqueioEntrada) -> BloqueioSaida:
    """
    Cria o bloqueio e devolve o schema com agendamentos_afetados preenchido.
    Nada e cancelado automaticamente.
    """
    if entrada.profissional_id is not None:
        obter_profissional(db, entrada.profissional_id)
    if entrada.data_hora_fim <= entrada.data_hora_inicio:
        raise BloqueioInvalido()
    bloqueio = Bloqueios(**entrada.model_dump())
    db.add(bloqueio)
    db.commit()

    saida = BloqueioSaida.model_validate(bloqueio)
    saida.agendamentos_afetados = _agendamentos_afetados(db, bloqueio)
    return saida


def listar_bloqueios(
    db: Session,
    profissional_id: int | None = None,
    a_partir_de: str | None = None,
) -> list[Bloqueios]:
    """
    Lista bloqueios, ordenados por inicio. Filtros opcionais:
    profissional_id (so os desse profissional) e a_partir_de ('YYYY-MM-DD').
    """
    query = db.query(Bloqueios)
    if profissional_id is not None:
        query = query.filter(Bloqueios.profissional_id == profissional_id)
    if a_partir_de is not None:
        query = query.filter(Bloqueios.data_hora_inicio >= f"{a_partir_de} 00:00")
    return query.order_by(Bloqueios.data_hora_inicio).all()


def remover_bloqueio(db: Session, bloqueio_id: int) -> None:
    """Remove o bloqueio de vez (nenhuma tabela aponta para ele)"""
    bloqueio = db.query(Bloqueios).filter(Bloqueios.id == bloqueio_id).first()
    if bloqueio is None:
        raise BloqueioNaoEncontrado()
    db.delete(bloqueio)
    db.commit()
