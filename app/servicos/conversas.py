"""
Estado da conversa do WhatsApp (tabela conversas): em que etapa o tutor
esta (cadastro, confirmacao...) e os dados parciais, em JSON. Fica no banco
para o bot nao perder o contexto se o app reiniciar.
"""

import json
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA_HORA
from app.models import Conversas


def obter_ou_criar_conversa(db: Session, telefone: str, agora: datetime) -> Conversas:
    """Devolve a conversa desse telefone, criando na etapa 'inicio' se nao existir."""
    conversa = db.query(Conversas).filter(Conversas.telefone == telefone).first()
    if conversa is not None:
        return conversa
    conversa = Conversas(telefone=telefone, etapa="inicio", dados_json="{}",
                         atualizado_em=agora.strftime(FORMATO_DATA_HORA))
    db.add(conversa)
    try:
        db.commit()
    except IntegrityError:
        # Outra mensagem do mesmo telefone criou a conversa ao mesmo tempo (UNIQUE)
        db.rollback()
        conversa = db.query(Conversas).filter(Conversas.telefone == telefone).one()
    return conversa


def ler_dados(conversa: Conversas) -> dict:
    """Dados parciais da conversa como dicionario."""
    return json.loads(conversa.dados_json or "{}")


def salvar_conversa(
    db: Session,
    conversa: Conversas,
    etapa: str,
    dados: dict,
    agora: datetime,
    cliente_id: int | None = None,
) -> None:
    """Grava a etapa, os dados parciais e (se informado) o cliente da conversa."""
    conversa.etapa = etapa
    conversa.dados_json = json.dumps(dados, ensure_ascii=False)
    conversa.atualizado_em = agora.strftime(FORMATO_DATA_HORA)
    if cliente_id is not None:
        conversa.cliente_id = cliente_id
    db.commit()
