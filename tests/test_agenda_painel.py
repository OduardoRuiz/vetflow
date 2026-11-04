"""
Testes da agenda exposta no painel (rotas/agenda.py + servicos/agenda.py).
Banco em memoria (conftest) + TestClient com override de get_db.
O relogio e travado com monkeypatch em app.relogio.agora_local (ponto unico).
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import Clientes, Expediente, Pets, Profissionais, ProfissionalServicos
from app.servicos.agenda import criar_agendamento
from app.servicos.usuarios import criar_usuario

AGORA = datetime(2026, 1, 5, 6, 0)  # segunda-feira; antecedencia de 2h -> 08:00 vale


@pytest.fixture
def client(engine):
    """TestClient usando o banco em memoria do conftest (override de get_db)"""
    def _get_db_teste():
        db = Session(bind=engine)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db_teste
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def agora_fixa(monkeypatch):
    """Trava o relogio das rotas no AGORA (ponto unico: app.relogio.agora_local)"""
    monkeypatch.setattr("app.relogio.agora_local", lambda: AGORA)


def _headers(client, db, papel, email):
    criar_usuario(db, "Usuario", email, "senha123456", papel)
    resp = client.post("/auth/login", data={"username": email, "password": "senha123456"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def headers_admin(client, db):
    return _headers(client, db, "admin", "admin@petshop.com")


@pytest.fixture
def headers_atendente(client, db):
    return _headers(client, db, "atendente", "atendente@petshop.com")


def _criar_agendamento(client, headers, dados, inicio="2026-01-05 09:00", **extra):
    corpo = {
        "cliente_id": dados.cliente.id,
        "pet_id": dados.pet.id,
        "servico_id": dados.servico_consulta.id,
        "inicio": inicio,
    }
    corpo.update(extra)
    return client.post("/agendamentos", headers=headers, json=corpo)


# ---------- horarios livres ----------

def test_horarios_dia_util_16_e_sabado_vazio(client, db, headers_admin, dados_basicos, agora_fixa):
    resp = client.get(
        f"/agenda/horarios?servico_id={dados_basicos.servico_consulta.id}&data=2026-01-05",
        headers=headers_admin,
    )
    assert resp.status_code == 200
    assert len(resp.json()) == 16
    assert resp.json()[0]["inicio"] == "2026-01-05 08:00"
    assert resp.json()[0]["profissional_ids"] == [dados_basicos.veterinario.id]

    # sabado nao tem expediente -> vazio
    resp = client.get(
        f"/agenda/horarios?servico_id={dados_basicos.servico_consulta.id}&data=2026-01-10",
        headers=headers_admin,
    )
    assert resp.json() == []


def test_horarios_servico_inexistente_404(client, headers_admin, agora_fixa):
    resp = client.get("/agenda/horarios?servico_id=999&data=2026-01-05", headers=headers_admin)
    assert resp.status_code == 404


# ---------- criar ----------

def test_criar_agendamento_201_origem_painel(client, db, headers_admin, dados_basicos, agora_fixa):
    resp = _criar_agendamento(client, headers_admin, dados_basicos)
    assert resp.status_code == 201
    corpo = resp.json()
    assert corpo["origem"] == "painel"
    assert corpo["status"] == "agendado"
    assert corpo["data_hora_inicio"] == "2026-01-05 09:00"
    assert corpo["data_hora_fim"] == "2026-01-05 09:30"  # consulta de 30 min
    assert corpo["cliente_nome"] == "Maria Silva"
    assert corpo["pet_nome"] == "Rex"
    assert corpo["servico_nome"] == "Consulta veterinaria"
    assert corpo["profissional_nome"] == "Dra. Ana Souza"


def test_criar_mesmo_horario_409(client, db, headers_admin, dados_basicos, agora_fixa):
    assert _criar_agendamento(client, headers_admin, dados_basicos).status_code == 201
    assert _criar_agendamento(client, headers_admin, dados_basicos).status_code == 409


def test_criar_agendamento_validações_422(client, db, headers_admin, dados_basicos, agora_fixa):
    # pet de outro cliente -> 422
    outro = Clientes(nome="Outro", telefone="5511777776666")
    db.add(outro)
    db.flush()
    pet_outro = Pets(cliente_id=outro.id, nome="Mimi", especie="gato")
    db.add(pet_outro)
    db.commit()
    resp = client.post("/agendamentos", headers=headers_admin, json={
        "cliente_id": dados_basicos.cliente.id, "pet_id": pet_outro.id,
        "servico_id": dados_basicos.servico_consulta.id, "inicio": "2026-01-05 09:00",
    })
    assert resp.status_code == 422

    # fora da janela maxima (mais de 30 dias) -> 422
    assert _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-02-10 09:00").status_code == 422
    # inicio com segundos -> 422
    assert _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05 09:00:30").status_code == 422
    # inicio com fuso -> 422
    assert _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05T09:00:00+00:00").status_code == 422
    # campo extra -> 422
    assert _criar_agendamento(client, headers_admin, dados_basicos, campo_extra=1).status_code == 422


# ---------- consultar / listar ----------

def test_listar_e_detalhe_com_filtros(client, db, headers_admin, dados_basicos, agora_fixa):
    ag1 = _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05 09:00").json()
    _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05 09:30")
    _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05 10:00")

    # detalhe por id traz nomes
    resp = client.get(f"/agendamentos/{ag1['id']}", headers=headers_admin)
    assert resp.status_code == 200
    assert resp.json()["cliente_nome"] == "Maria Silva"

    # lista ordenada por horario, limite respeitado
    assert len(client.get("/agendamentos", headers=headers_admin).json()) == 3
    lista = client.get("/agendamentos?limite=2", headers=headers_admin).json()
    assert len(lista) == 2
    assert [a["data_hora_inicio"] for a in lista] == ["2026-01-05 09:00", "2026-01-05 09:30"]

    # filtros: data, profissional, status
    assert len(client.get("/agendamentos?data=2026-01-05", headers=headers_admin).json()) == 3
    assert len(client.get("/agendamentos?data=2026-01-06", headers=headers_admin).json()) == 0
    assert len(client.get(
        f"/agendamentos?profissional_id={dados_basicos.veterinario.id}", headers=headers_admin).json()) == 3
    assert len(client.get("/agendamentos?status=agendado", headers=headers_admin).json()) == 3
    assert len(client.get("/agendamentos?status=confirmado", headers=headers_admin).json()) == 0
    # status invalido -> 422
    assert client.get("/agendamentos?status=xyz", headers=headers_admin).status_code == 422
    # limite fora de 1..100 -> 422
    assert client.get("/agendamentos?limite=0", headers=headers_admin).status_code == 422
    assert client.get("/agendamentos?limite=-1", headers=headers_admin).status_code == 422
    assert client.get("/agendamentos?limite=101", headers=headers_admin).status_code == 422

    # apos cancelar, some do filtro status=agendado
    client.post(f"/agendamentos/{ag1['id']}/cancelar", headers=headers_admin)
    assert len(client.get("/agendamentos?status=agendado", headers=headers_admin).json()) == 2
    assert len(client.get("/agendamentos?status=cancelado", headers=headers_admin).json()) == 1


def test_listar_filtro_profissional_separa_agendamentos(client, db, headers_admin, dados_basicos, agora_fixa):
    """Dois profissionais com o mesmo servico e um agendamento cada no mesmo horario:
    o filtro profissional_id devolve so o agendamento daquele profissional"""
    vet2 = Profissionais(nome="Dr. Pedro", tipo="veterinario")
    db.add(vet2)
    db.flush()
    db.add(ProfissionalServicos(profissional_id=vet2.id, servico_id=dados_basicos.servico_consulta.id))
    for dia in range(5):  # mesmo expediente do fixture: seg a sex, 08-12 e 14-18
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia, hora_inicio="08:00", hora_fim="12:00"))
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia, hora_inicio="14:00", hora_fim="18:00"))
    db.commit()

    ag1 = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, datetime(2026, 1, 5, 9, 0), AGORA,
    )
    ag2 = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, datetime(2026, 1, 5, 9, 0), AGORA,
    )
    assert ag1.profissional_id == dados_basicos.veterinario.id  # id menor, tenta primeiro
    assert ag2.profissional_id == vet2.id                         # o outro prof cobre o mesmo horario

    a = dados_basicos.veterinario.id
    b = vet2.id
    so_a = client.get(f"/agendamentos?data=2026-01-05&profissional_id={a}", headers=headers_admin).json()
    so_b = client.get(f"/agendamentos?data=2026-01-05&profissional_id={b}", headers=headers_admin).json()
    todos = client.get("/agendamentos?data=2026-01-05", headers=headers_admin).json()
    assert [x["id"] for x in so_a] == [ag1.id]
    assert [x["id"] for x in so_b] == [ag2.id]
    assert sorted(x["id"] for x in todos) == sorted([ag1.id, ag2.id])


# ---------- cancelar ----------

def test_cancelar_volta_horario_e_nao_repete(client, db, headers_admin, dados_basicos, agora_fixa):
    ag = _criar_agendamento(client, headers_admin, dados_basicos).json()

    resp = client.post(f"/agendamentos/{ag['id']}/cancelar", headers=headers_admin)
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelado"

    # o horario 09:00 volta a aparecer nos livres
    resp = client.get(
        f"/agenda/horarios?servico_id={dados_basicos.servico_consulta.id}&data=2026-01-05",
        headers=headers_admin,
    )
    assert "2026-01-05 09:00" in [h["inicio"] for h in resp.json()]

    # cancelar de novo -> 409; inexistente -> 404
    assert client.post(f"/agendamentos/{ag['id']}/cancelar", headers=headers_admin).status_code == 409
    assert client.post("/agendamentos/999/cancelar", headers=headers_admin).status_code == 404


# ---------- mudar status ----------

def test_transicoes_de_status(client, db, headers_admin, dados_basicos, agora_fixa):
    ag = _criar_agendamento(client, headers_admin, dados_basicos).json()

    # agendado -> confirmado -> concluido funcionam
    resp = client.post(f"/agendamentos/{ag['id']}/status", headers=headers_admin, json={"status": "confirmado"})
    assert resp.status_code == 200 and resp.json()["status"] == "confirmado"
    resp = client.post(f"/agendamentos/{ag['id']}/status", headers=headers_admin, json={"status": "concluido"})
    assert resp.status_code == 200 and resp.json()["status"] == "concluido"

    # concluido -> confirmado -> 409
    assert client.post(f"/agendamentos/{ag['id']}/status", headers=headers_admin,
                       json={"status": "confirmado"}).status_code == 409
    # status invalido no schema -> 422 ("cancelado" nao e permitido aqui, nem "xyz")
    assert client.post(f"/agendamentos/{ag['id']}/status", headers=headers_admin,
                       json={"status": "cancelado"}).status_code == 422
    assert client.post(f"/agendamentos/{ag['id']}/status", headers=headers_admin,
                       json={"status": "xyz"}).status_code == 422
    # inexistente -> 404
    assert client.post("/agendamentos/999/status", headers=headers_admin,
                       json={"status": "confirmado"}).status_code == 404

    # cancelado -> qualquer coisa -> 409
    ag2 = _criar_agendamento(client, headers_admin, dados_basicos, inicio="2026-01-05 10:00").json()
    client.post(f"/agendamentos/{ag2['id']}/cancelar", headers=headers_admin)
    assert client.post(f"/agendamentos/{ag2['id']}/status", headers=headers_admin,
                       json={"status": "confirmado"}).status_code == 409


# ---------- seguranca ----------

def test_sem_token_401_e_atendente_403(client, headers_atendente, dados_basicos):
    assert client.get("/agenda/horarios?servico_id=1&data=2026-01-05").status_code == 401
    assert client.post("/agendamentos", json={}).status_code == 401
    assert client.get("/agendamentos", headers=headers_atendente).status_code == 403
    assert client.get("/agenda/horarios?servico_id=1&data=2026-01-05", headers=headers_atendente).status_code == 403
    assert client.post("/agendamentos/1/cancelar", headers=headers_atendente).status_code == 403
    assert client.post("/agendamentos/1/status", headers=headers_atendente, json={"status": "confirmado"}).status_code == 403
