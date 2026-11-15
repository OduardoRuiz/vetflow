"""Testes de app/servicos/mensagens.py (banco em memoria do conftest)."""

from datetime import datetime

from app.models import MensagensLog
from app.servicos.mensagens import registrar_entrada, registrar_saida

AGORA = datetime(2026, 11, 15, 10, 30)
TEL = "5511900000001"


def test_registra_entrada(db):
    assert registrar_entrada(db, "ID1", TEL, "oi", AGORA) is True
    linha = db.query(MensagensLog).one()
    assert (linha.mensagem_externa_id, linha.telefone, linha.direcao, linha.texto, linha.criado_em) == (
        "ID1", TEL, "entrada", "oi", "2026-11-15 10:30")


def test_entrada_repetida_devolve_false_e_nao_duplica(db):
    assert registrar_entrada(db, "ID1", TEL, "oi", AGORA) is True
    assert registrar_entrada(db, "ID1", TEL, "oi", AGORA) is False
    assert db.query(MensagensLog).count() == 1


def test_ids_diferentes_gravam_os_dois(db):
    registrar_entrada(db, "ID1", TEL, "oi", AGORA)
    registrar_entrada(db, "ID2", TEL, "oi de novo", AGORA)
    assert db.query(MensagensLog).count() == 2


def test_entrada_de_midia_sem_texto(db):
    assert registrar_entrada(db, "ID1", TEL, None, AGORA) is True
    assert db.query(MensagensLog).one().texto is None


def test_corrida_o_unique_do_banco_barra_e_faz_rollback(db, monkeypatch):
    """
    Simula duas entregas simultaneas do mesmo webhook: a checagem previa
    "nao ve" a linha que ja existe e quem barra e o UNIQUE do banco.
    """
    registrar_entrada(db, "ID1", TEL, "oi", AGORA)
    consulta_original = db.query

    class ConsultaQueNaoAcha:
        def __init__(self, *a):
            self._q = consulta_original(*a)

        def filter(self, *a):
            return self

        def first(self):
            return None

    monkeypatch.setattr(db, "query", lambda *a: ConsultaQueNaoAcha(*a))
    chamou_rollback = []
    rollback_original = db.rollback
    monkeypatch.setattr(db, "rollback", lambda: (chamou_rollback.append(1), rollback_original()))

    assert registrar_entrada(db, "ID1", TEL, "oi", AGORA) is False
    assert chamou_rollback == [1]
    monkeypatch.undo()
    assert db.query(MensagensLog).count() == 1


def test_registra_saida(db):
    registrar_saida(db, TEL, "Eco: oi", AGORA)
    linha = db.query(MensagensLog).one()
    assert (linha.mensagem_externa_id, linha.direcao, linha.texto, linha.criado_em) == (
        None, "saida", "Eco: oi", "2026-11-15 10:30")


def test_varias_saidas_sem_id_nao_conflitam(db):
    """UNIQUE permite varios NULL: saidas sem id externo nao colidem."""
    registrar_saida(db, TEL, "a", AGORA)
    registrar_saida(db, TEL, "b", AGORA)
    assert db.query(MensagensLog).filter(MensagensLog.direcao == "saida").count() == 2
