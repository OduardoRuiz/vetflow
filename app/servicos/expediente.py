"""
Regras de negocio do expediente semanal dos profissionais.
Validacoes que precisam do banco (alinhamento ao slot_minutos lido de
configuracoes, sobreposicao de trechos) ficam aqui, no servico.
"""

from sqlalchemy.orm import Session

from app.erros import ExpedienteInvalido, ExpedienteNaoEncontrado, ExpedienteSobreposto
from app.models import Expediente
from app.schemas import ExpedienteEntrada
from app.servicos.agenda import ler_configuracoes
from app.servicos.profissionais import obter_profissional


def _minutos_desde_meia_noite(hora: str) -> int:
    """Converte 'HH:MM' em minutos desde 00:00"""
    h, m = hora.split(":")
    return int(h) * 60 + int(m)


def criar_expediente(db: Session, profissional_id: int, entrada: ExpedienteEntrada) -> Expediente:
    """
    Cria um trecho de expediente. Regras: fim > inicio; inicio e fim
    alinhados ao slot_minutos (ex.: 08:00 e 08:30 com slot 30); nao pode
    sobrepor outro trecho do mesmo profissional no mesmo dia (trechos que
    apenas se tocam, como 08:00-12:00 e 12:00-14:00, sao permitidos).
    """
    obter_profissional(db, profissional_id)
    slot_minutos = ler_configuracoes(db)[0]

    ini = _minutos_desde_meia_noite(entrada.hora_inicio)
    fim = _minutos_desde_meia_noite(entrada.hora_fim)
    if fim <= ini:
        raise ExpedienteInvalido("hora_fim deve ser maior que hora_inicio.")
    if ini % slot_minutos != 0 or fim % slot_minutos != 0:
        raise ExpedienteInvalido(
            f"Horarios devem ser alinhados ao slot de {slot_minutos} minutos (ex.: 08:00, 08:30)."
        )

    for existente in (
        db.query(Expediente)
        .filter(
            Expediente.profissional_id == profissional_id,
            Expediente.dia_semana == entrada.dia_semana,
        )
        .all()
    ):
        e_ini = _minutos_desde_meia_noite(existente.hora_inicio)
        e_fim = _minutos_desde_meia_noite(existente.hora_fim)
        # sobreposicao: inicio < fim do outro E fim > inicio do outro (tocar nao conta)
        if ini < e_fim and fim > e_ini:
            raise ExpedienteSobreposto()

    expediente = Expediente(
        profissional_id=profissional_id,
        dia_semana=entrada.dia_semana,
        hora_inicio=entrada.hora_inicio,
        hora_fim=entrada.hora_fim,
    )
    db.add(expediente)
    db.commit()
    return expediente


def listar_expediente(db: Session, profissional_id: int) -> list[Expediente]:
    """Lista os trechos do profissional, ordenados por dia e hora"""
    obter_profissional(db, profissional_id)
    return (
        db.query(Expediente)
        .filter(Expediente.profissional_id == profissional_id)
        .order_by(Expediente.dia_semana, Expediente.hora_inicio)
        .all()
    )


def remover_expediente(db: Session, expediente_id: int) -> None:
    """Remove o trecho de expediente de vez (nenhuma tabela aponta para ele)"""
    expediente = db.query(Expediente).filter(Expediente.id == expediente_id).first()
    if expediente is None:
        raise ExpedienteNaoEncontrado()
    db.delete(expediente)
    db.commit()
