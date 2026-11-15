"""Leitura de valores simples da tabela configuracoes (ex.: nome do estabelecimento)."""

from sqlalchemy.orm import Session

from app.models import Configuracoes


def obter_configuracao(db: Session, chave: str, padrao: str) -> str:
    """Valor da configuracao `chave`, ou `padrao` se ela nao existir."""
    linha = db.query(Configuracoes).filter(Configuracoes.chave == chave).first()
    return linha.valor if linha is not None else padrao
