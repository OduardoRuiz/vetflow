"""
Agendador (APScheduler) que roda DENTRO do app: todo dia, na hora de
AGENDADOR_HORA (padrao 12h), chama a rotina de recompra.

Atencao: com mais de um processo do uvicorn (--workers N) cada um teria o
seu agendador e os lembretes sairiam repetidos; rode com 1 worker.
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app import relogio
from app.config import config
from app.db import SessionLocal
from app.whatsapp.lembretes import rodar_lembretes


def tarefa_recompra() -> None:
    """O que o agendador executa: uma rodada de lembretes com sessao propria."""
    with SessionLocal() as db:
        rodar_lembretes(db, relogio.agora_local())


def criar_agendador() -> BackgroundScheduler:
    """Agendador com a tarefa diaria da recompra (ainda parado)."""
    agendador = BackgroundScheduler()
    agendador.add_job(
        tarefa_recompra,
        CronTrigger(hour=config.agendador_hora, minute=0),
        id="recompra_diaria",
        max_instances=1,      # nunca duas rodadas ao mesmo tempo
        coalesce=True,        # se o app estava parado, roda uma vez so
        misfire_grace_time=3600,
    )
    return agendador
