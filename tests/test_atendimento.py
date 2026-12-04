"""
Testes do transbordo no painel: servico (listar quem espera atendente, devolver
ao bot) e rotas /atendimentos (so admin). Banco em memoria; relogio travado.
"""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import relogio
from app.db import get_db
from app.erros import AtendimentoNaoEncontrado
from app.main import app
from app.models import Conversas
from app.seguranca import criar_token
from app.servicos import relatorios
from app.servicos.conversas import (
    devolver_ao_bot,
    iniciar_atendimento_humano,
    ler_dados,
    listar_aguardando_atendente,
    obter_ou_criar_conversa,
    salvar_conversa,
)
from app.servicos.usuarios import criar_usuario

AGORA = datetime(2026, 11, 16, 12, 0)
TEL_SEM_CADASTRO = "5511900000055"


def em_atendimento(db, telefone, desde, cliente_id=None):
    c = obter_ou_criar_conversa(db, telefone, desde)
    iniciar_atendimento_humano(db, c, desde, cliente_id)
    return c


# ---------- servico ----------

def test_lista_so_quem_esta_com_a_equipe_e_no_prazo(db, dados_basicos):
    cli = dados_basicos.cliente
    nova = em_atendimento(db, cli.telefone, AGORA - timedelta(minutes=5), cli.id)
    antiga = em_atendimento(db, TEL_SEM_CADASTRO, AGORA - timedelta(hours=2))
    em_atendimento(db, "5511900000066", AGORA - timedelta(hours=24))                # prazo vencido
    salvar_conversa(db, obter_ou_criar_conversa(db, "5511900000077", AGORA), "livre", {}, AGORA)
    lista = listar_aguardando_atendente(db, AGORA)
    assert [a.conversa_id for a in lista] == [antiga.id, nova.id]                   # quem espera ha mais tempo primeiro
    a = lista[1]
    assert (a.cliente_id, a.cliente_nome, a.telefone) == (cli.id, "Maria Silva", cli.telefone)
    assert (a.desde, a.volta_ao_bot_em) == ("2026-11-16 11:55", "2026-11-17 11:55")
    assert (lista[0].cliente_id, lista[0].cliente_nome) == (None, None)


def test_lista_em_ordem_de_espera_nao_de_cadastro(db):
    """Quem pediu antes aparece primeiro, mesmo que a conversa tenha sido criada depois."""
    a = em_atendimento(db, "5511900000001", AGORA - timedelta(hours=1))
    b = em_atendimento(db, "5511900000002", AGORA - timedelta(hours=2))
    c = em_atendimento(db, "5511900000003", AGORA - timedelta(minutes=30))
    assert [x.conversa_id for x in listar_aguardando_atendente(db, AGORA)] == [b.id, a.id, c.id]


def test_lista_vazia(db):
    assert listar_aguardando_atendente(db, AGORA) == []


def test_devolver_ao_bot(db, dados_basicos):
    c = em_atendimento(db, dados_basicos.cliente.telefone, AGORA - timedelta(hours=1), dados_basicos.cliente.id)
    devolver_ao_bot(db, c.id, AGORA)
    db.refresh(c)
    assert (c.etapa, ler_dados(c), c.atualizado_em, c.cliente_id) == (
        "livre", {}, "2026-11-16 12:00", dados_basicos.cliente.id)
    assert listar_aguardando_atendente(db, AGORA) == []


@pytest.mark.parametrize("etapa, desde", [("livre", AGORA), ("confirmar", AGORA), ("humano", AGORA - timedelta(hours=24))])
def test_devolver_conversa_que_nao_esta_com_a_equipe(db, etapa, desde):
    c = obter_ou_criar_conversa(db, TEL_SEM_CADASTRO, desde)
    salvar_conversa(db, c, etapa, {"x": 1}, desde)
    with pytest.raises(AtendimentoNaoEncontrado):
        devolver_ao_bot(db, c.id, AGORA)
    db.refresh(c)
    assert (c.etapa, ler_dados(c)) == (etapa, {"x": 1})   # nada mudou


def test_devolver_conversa_inexistente(db):
    with pytest.raises(AtendimentoNaoEncontrado):
        devolver_ao_bot(db, 999, AGORA)


def test_resumo_conta_atendimentos_aguardando(db, dados_basicos):
    assert relatorios.resumo_painel(db, AGORA).atendimentos_aguardando == 0
    em_atendimento(db, dados_basicos.cliente.telefone, AGORA, dados_basicos.cliente.id)
    em_atendimento(db, TEL_SEM_CADASTRO, AGORA - timedelta(hours=25))   # vencida nao conta
    assert relatorios.resumo_painel(db, AGORA).atendimentos_aguardando == 1


# ---------- rotas ----------

@pytest.fixture
def client(engine, monkeypatch):
    def _get_db_teste():
        db = Session(bind=engine)
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(relogio, "agora_local", lambda: AGORA)
    app.dependency_overrides[get_db] = _get_db_teste
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def h(db):
    admin = criar_usuario(db, "Admin", "admin@vet.com", "senha123", "admin")
    return {"Authorization": f"Bearer {criar_token(admin.id, 'admin', AGORA)}"}


@pytest.fixture
def h_atendente(db):
    u = criar_usuario(db, "Ana", "ana@vet.com", "senha123", "atendente")
    return {"Authorization": f"Bearer {criar_token(u.id, 'atendente', AGORA)}"}


def test_rotas_sem_login_401_e_atendente_403(client, h_atendente):
    for metodo, rota in (("get", "/atendimentos"), ("post", "/atendimentos/1/devolver")):
        assert getattr(client, metodo)(rota).status_code == 401
        assert getattr(client, metodo)(rota, headers=h_atendente).status_code == 403


def test_rota_lista_e_devolve(client, h, db, dados_basicos):
    c = em_atendimento(db, dados_basicos.cliente.telefone, AGORA - timedelta(minutes=30), dados_basicos.cliente.id)
    assert client.get("/atendimentos", headers=h).json() == [{
        "conversa_id": c.id, "cliente_id": dados_basicos.cliente.id, "cliente_nome": "Maria Silva",
        "telefone": dados_basicos.cliente.telefone, "desde": "2026-11-16 11:30", "volta_ao_bot_em": "2026-11-17 11:30",
    }]
    assert client.get("/relatorios/resumo", headers=h).json()["atendimentos_aguardando"] == 1
    assert client.post(f"/atendimentos/{c.id}/devolver", headers=h).status_code == 204
    assert client.get("/atendimentos", headers=h).json() == []
    db.expire_all()   # a rota gravou por outra sessao
    assert db.query(Conversas).filter(Conversas.id == c.id).one().etapa == "livre"
    r = client.post(f"/atendimentos/{c.id}/devolver", headers=h)   # de novo: ja voltou
    assert r.status_code == 404 and "bot ja responde" in r.json()["detail"]
