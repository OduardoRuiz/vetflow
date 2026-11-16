"""
Pecas usadas por todas as ferramentas do bot: o Contexto injetado pelo
codigo, a base dos argumentos (extra="forbid") e a formatacao de texto.
"""

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA_HORA

DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
PEDIDO_SIM_NAO = "Responda somente *sim* ou *não*."


@dataclass(frozen=True)
class Contexto:
    """O que o codigo injeta em toda ferramenta (nunca vem do LLM)."""
    db: Session
    cliente_id: int
    agora: datetime
    textos_tutor: str = ""  # mensagens recentes do tutor: confere dados que a IA diz que ele deu


class ArgsBase(BaseModel):
    """Base dos argumentos vindos do LLM: campo a mais (ex.: cliente_id) e recusado."""
    model_config = ConfigDict(extra="forbid")


def formatar_quando(inicio: str) -> str:
    """'2026-11-17 10:00' -> 'terça, 17/11 às 10:00'"""
    momento = datetime.strptime(inicio, FORMATO_DATA_HORA)
    return f"{DIAS_SEMANA[momento.weekday()]}, {momento:%d/%m} às {momento:%H:%M}"


def formatar_reais(centavos: int) -> str:
    """15000 -> 'R$ 150,00'"""
    return f"R$ {centavos // 100},{centavos % 100:02d}"
