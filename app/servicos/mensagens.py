"""
Servico de log das mensagens do WhatsApp (tabela mensagens_log).

registrar_entrada descarta mensagens repetidas (a Evolution pode reenviar o
mesmo webhook): checa antes E usa o UNIQUE de mensagem_externa_id como
garantia final. Nao conhece HTTP nem WhatsApp: recebe dados simples.
"""

from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA_HORA
from app.models import MensagensLog


def registrar_entrada(db: Session, id_externo: str, telefone: str, texto: str | None, agora: datetime) -> bool:
    """Grava a mensagem recebida. Devolve False se esse id_externo ja foi gravado (repetida)."""
    ja_existe = db.query(MensagensLog.id).filter(MensagensLog.mensagem_externa_id == id_externo).first()
    if ja_existe is not None:
        return False
    db.add(MensagensLog(
        mensagem_externa_id=id_externo,
        telefone=telefone,
        direcao="entrada",
        texto=texto,
        criado_em=agora.strftime(FORMATO_DATA_HORA),
    ))
    try:
        db.commit()
    except IntegrityError:
        # Unica restricao que pode falhar aqui e o UNIQUE de mensagem_externa_id:
        # outro processamento do mesmo webhook gravou primeiro (corrida).
        db.rollback()
        return False
    return True


def ultimas_mensagens(db: Session, telefone: str, limite: int = 10) -> list[tuple[str, str]]:
    """
    As `limite` mensagens de texto mais recentes desse telefone, da mais antiga
    para a mais nova, como (direcao, texto). Midias (texto None) ficam de fora.
    """
    linhas = (
        db.query(MensagensLog.direcao, MensagensLog.texto)
        .filter(MensagensLog.telefone == telefone, MensagensLog.texto.is_not(None))
        .order_by(MensagensLog.id.desc())
        .limit(limite)
        .all()
    )
    return [(direcao, texto) for direcao, texto in reversed(linhas)]


def registrar_saida(db: Session, telefone: str, texto: str, agora: datetime) -> None:
    """Grava a mensagem que o bot enviou (sem id externo)."""
    db.add(MensagensLog(
        telefone=telefone,
        direcao="saida",
        texto=texto,
        criado_em=agora.strftime(FORMATO_DATA_HORA),
    ))
    db.commit()
