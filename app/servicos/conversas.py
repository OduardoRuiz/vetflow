"""
Estado da conversa do WhatsApp (tabela conversas): em que etapa o tutor
esta (cadastro, confirmacao...) e os dados parciais, em JSON. Fica no banco
para o bot nao perder o contexto se o app reiniciar.
"""

import json
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA_HORA
from app.erros import AtendimentoNaoEncontrado
from app.models import Conversas
from app.schemas import AtendimentoAguardando

# Transbordo: o tutor pediu um atendente; o bot fica calado ate o painel devolver a
# conversa ou ate passar este prazo (rede de seguranca se a equipe esquecer)
ETAPA_HUMANO = "humano"
HORAS_ATENDIMENTO_HUMANO = 24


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


def iniciar_atendimento_humano(db: Session, conversa: Conversas, agora: datetime, cliente_id: int) -> None:
    """Passa a conversa para a equipe: descarta acao pendente e o bot para de responder."""
    salvar_conversa(db, conversa, ETAPA_HUMANO, {}, agora, cliente_id=cliente_id)


def em_atendimento_humano(conversa: Conversas, agora: datetime) -> bool:
    """True se a conversa esta com a equipe e o prazo de HORAS_ATENDIMENTO_HUMANO nao venceu."""
    if conversa.etapa != ETAPA_HUMANO:
        return False
    desde = datetime.strptime(conversa.atualizado_em, FORMATO_DATA_HORA)
    return agora < desde + timedelta(hours=HORAS_ATENDIMENTO_HUMANO)


def listar_aguardando_atendente(db: Session, agora: datetime) -> list[AtendimentoAguardando]:
    """Conversas com a equipe e dentro do prazo, da que espera ha mais tempo para a mais nova."""
    conversas = (db.query(Conversas).filter(Conversas.etapa == ETAPA_HUMANO)
                 .order_by(Conversas.atualizado_em, Conversas.id).all())
    lista = []
    for c in conversas:
        if not em_atendimento_humano(c, agora):
            continue  # prazo vencido: o bot ja voltou
        desde = datetime.strptime(c.atualizado_em, FORMATO_DATA_HORA)
        lista.append(AtendimentoAguardando(
            conversa_id=c.id,
            cliente_id=c.cliente_id,
            cliente_nome=c.cliente.nome if c.cliente else None,
            telefone=c.telefone,
            desde=c.atualizado_em,
            volta_ao_bot_em=(desde + timedelta(hours=HORAS_ATENDIMENTO_HUMANO)).strftime(FORMATO_DATA_HORA),
        ))
    return lista


def devolver_ao_bot(db: Session, conversa_id: int, agora: datetime) -> None:
    """A equipe terminou: a conversa volta para o bot (etapa 'livre'). Sem mensagem ao tutor."""
    conversa = db.get(Conversas, conversa_id)
    if conversa is None or not em_atendimento_humano(conversa, agora):
        raise AtendimentoNaoEncontrado()
    salvar_conversa(db, conversa, "livre", {}, agora)
