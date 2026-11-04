"""
Testes do CRUD do catalogo (servicos, profissionais, vinculos, expediente,
bloqueios) e da integracao com a agenda. Banco em memoria (conftest) +
TestClient com override de get_db. Todas as rotas exigem papel admin.
"""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import Agendamentos, Expediente, Profissionais, ProfissionalServicos
from app.servicos.agenda import cancelar_agendamento, criar_agendamento, listar_horarios_livres
from app.servicos.usuarios import criar_usuario

AGORA = datetime(2026, 1, 5, 6, 0)  # segunda-feira de manha; antecedencia minima 2h -> 08:00 vale
SEGUNDA = date(2026, 1, 5)
NOVE_HORAS = datetime(2026, 1, 5, 9, 0)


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


def _criar_servico(client, headers, nome="Consulta", categoria="consulta", duracao=30, preco=15000):
    return client.post("/servicos", headers=headers, json={
        "nome": nome, "categoria": categoria, "duracao_min": duracao, "preco_centavos": preco,
    })


def _criar_prof(client, headers, nome="Dra. Ana", tipo="veterinario"):
    return client.post("/profissionais", headers=headers, json={"nome": nome, "tipo": tipo})


def _add_vet2(db, dados):
    """Segundo veterinario ativo, vinculado a consulta e com o mesmo expediente"""
    vet2 = Profissionais(nome="Dr. Pedro", tipo="veterinario")
    db.add(vet2)
    db.flush()
    db.add(ProfissionalServicos(profissional_id=vet2.id, servico_id=dados.servico_consulta.id))
    for dia in range(5):  # segunda a sexta, 08:00-12:00 e 14:00-18:00
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia, hora_inicio="08:00", hora_fim="12:00"))
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia, hora_inicio="14:00", hora_fim="18:00"))
    db.commit()
    return vet2


def _dois_agendamentos_mesmo_horario(db, dados, vet2):
    """Cria 2 agendamentos de consulta as 09:00: o 1o vai para o vet (id menor), o 2o para o vet2"""
    ag1 = criar_agendamento(
        db, dados.cliente.id, dados.pet.id, dados.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    ag2 = criar_agendamento(
        db, dados.cliente.id, dados.pet.id, dados.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    assert ag1.profissional_id == dados.veterinario.id
    assert ag2.profissional_id == vet2.id
    return ag1, ag2


# ---------- servicos ----------

def test_criar_servico_ok(client, headers_admin):
    resp = _criar_servico(client, headers_admin)
    assert resp.status_code == 201
    corpo = resp.json()
    assert corpo["ativo"] is True
    assert corpo["duracao_min"] == 30
    assert corpo["preco_centavos"] == 15000


@pytest.mark.parametrize("dados", [
    {"duracao_min": 0},
    {"duracao_min": -5},
    {"preco_centavos": -1},
    {"categoria": "banho"},  # categoria invalida
])
def test_servico_invalido_422(client, headers_admin, dados):
    base = {"nome": "X", "categoria": "consulta", "duracao_min": 30, "preco_centavos": 100}
    base.update(dados)
    assert client.post("/servicos", headers=headers_admin, json=base).status_code == 422


def test_desativar_reativar_servico(client, headers_admin):
    s = _criar_servico(client, headers_admin).json()
    assert len(client.get("/servicos", headers=headers_admin).json()) == 1

    resp = client.post(f"/servicos/{s['id']}/desativar", headers=headers_admin)
    assert resp.json()["ativo"] is False
    assert client.get("/servicos", headers=headers_admin).json() == []
    assert len(client.get("/servicos?incluir_inativos=true", headers=headers_admin).json()) == 1

    resp = client.post(f"/servicos/{s['id']}/reativar", headers=headers_admin)
    assert resp.json()["ativo"] is True
    assert len(client.get("/servicos", headers=headers_admin).json()) == 1


def test_atualizar_servico_e_nome_null_422(client, headers_admin):
    s = _criar_servico(client, headers_admin).json()
    resp = client.patch(f"/servicos/{s['id']}", headers=headers_admin, json={"duracao_min": 45})
    assert resp.status_code == 200 and resp.json()["duracao_min"] == 45
    assert client.patch(f"/servicos/{s['id']}", headers=headers_admin, json={"nome": None}).status_code == 422


# ---------- profissionais ----------

def test_criar_profissional_ok_e_tipo_invalido_422(client, headers_admin):
    resp = _criar_prof(client, headers_admin)
    assert resp.status_code == 201
    assert resp.json()["ativo"] is True
    assert client.post("/profissionais", headers=headers_admin,
                       json={"nome": "X", "tipo": "tosador"}).status_code == 422


def test_desativar_reativar_profissional(client, headers_admin):
    p = _criar_prof(client, headers_admin).json()
    assert client.post(f"/profissionais/{p['id']}/desativar", headers=headers_admin).json()["ativo"] is False
    assert client.get("/profissionais", headers=headers_admin).json() == []
    assert len(client.get("/profissionais?incluir_inativos=true", headers=headers_admin).json()) == 1
    assert client.post(f"/profissionais/{p['id']}/reativar", headers=headers_admin).json()["ativo"] is True


# ---------- vinculo profissional-servico ----------

def test_vinculo_adicionar_repetido_remover(client, headers_admin):
    s = _criar_servico(client, headers_admin).json()
    p = _criar_prof(client, headers_admin).json()

    resp = client.post(f"/profissionais/{p['id']}/servicos", headers=headers_admin, json={"servico_id": s["id"]})
    assert resp.status_code == 201
    # repetido -> 409
    assert client.post(f"/profissionais/{p['id']}/servicos", headers=headers_admin,
                       json={"servico_id": s["id"]}).status_code == 409
    # listagem do prof traz o servico
    servicos = client.get(f"/profissionais/{p['id']}/servicos", headers=headers_admin).json()
    assert [x["id"] for x in servicos] == [s["id"]]
    # remover -> 204; remover de novo -> 404
    assert client.delete(f"/profissionais/{p['id']}/servicos/{s['id']}", headers=headers_admin).status_code == 204
    assert client.delete(f"/profissionais/{p['id']}/servicos/{s['id']}", headers=headers_admin).status_code == 404


def test_vinculo_exige_prof_e_servico_ativos(client, headers_admin):
    s = _criar_servico(client, headers_admin).json()
    p = _criar_prof(client, headers_admin).json()
    client.post(f"/servicos/{s['id']}/desativar", headers=headers_admin)
    client.post(f"/profissionais/{p['id']}/desativar", headers=headers_admin)
    # servico inativo -> 404; prof inativo -> 404
    assert client.post(f"/profissionais/{p['id']}/servicos", headers=headers_admin,
                       json={"servico_id": s["id"]}).status_code == 404
    s2 = _criar_servico(client, headers_admin, nome="Banho", categoria="estetica", duracao=120).json()
    p2 = _criar_prof(client, headers_admin, nome="Carlos", tipo="esteticista").json()
    client.post(f"/profissionais/{p2['id']}/desativar", headers=headers_admin)
    assert client.post(f"/profissionais/{p2['id']}/servicos", headers=headers_admin,
                       json={"servico_id": s2["id"]}).status_code == 404


def test_remover_vinculo_com_agendamento_409(client, db, headers_admin, dados_basicos):
    """Vinculo com agendamento ativo nao pode ser removido (409)"""
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    resp = client.delete(
        f"/profissionais/{dados_basicos.veterinario.id}/servicos/{dados_basicos.servico_consulta.id}",
        headers=headers_admin,
    )
    assert resp.status_code == 409
    # mesmo depois de cancelar o agendamento continua 409: agora a checagem
    # conta QUALQUER agendamento do par (historico), e alem dela a FK de
    # agendamentos -> profissional_servicos (sem ON DELETE) barra no banco
    cancelar_agendamento(db, ag.id)
    resp = client.delete(
        f"/profissionais/{dados_basicos.veterinario.id}/servicos/{dados_basicos.servico_consulta.id}",
        headers=headers_admin,
    )
    assert resp.status_code == 409


# ---------- expediente ----------

def test_expediente_criar_e_validacoes(client, headers_admin):
    p = _criar_prof(client, headers_admin).json()
    # ok
    resp = client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 0, "hora_inicio": "08:00", "hora_fim": "12:00"})
    assert resp.status_code == 201
    # formato invalido / hora impossivel -> 422
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 0, "hora_inicio": "8:00", "hora_fim": "12:00"}).status_code == 422
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 1, "hora_inicio": "25:00", "hora_fim": "26:00"}).status_code == 422
    # fim <= inicio -> 422
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 1, "hora_inicio": "14:00", "hora_fim": "14:00"}).status_code == 422
    # nao alinhado ao slot de 30 min -> 422
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 1, "hora_inicio": "08:15", "hora_fim": "09:15"}).status_code == 422
    # dia_semana 7 -> 422
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 7, "hora_inicio": "08:00", "hora_fim": "09:00"}).status_code == 422
    # sobreposto ao 08:00-12:00 do dia 0 -> 409
    assert client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 0, "hora_inicio": "11:00", "hora_fim": "13:00"}).status_code == 409
    # trecho que apenas toca (12:00-14:00) -> 201
    resp = client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                       json={"dia_semana": 0, "hora_inicio": "12:00", "hora_fim": "14:00"})
    assert resp.status_code == 201
    # listagem ordenada
    lista = client.get(f"/profissionais/{p['id']}/expediente", headers=headers_admin).json()
    assert [(e["dia_semana"], e["hora_inicio"]) for e in lista] == [(0, "08:00"), (0, "12:00")]
    # remover -> 204; remover de novo -> 404
    assert client.delete(f"/expediente/{lista[0]['id']}", headers=headers_admin).status_code == 204
    assert client.delete(f"/expediente/{lista[0]['id']}", headers=headers_admin).status_code == 404


def test_expediente_profissional_inexistente_404(client, headers_admin):
    resp = client.post("/profissionais/999/expediente", headers=headers_admin,
                       json={"dia_semana": 0, "hora_inicio": "08:00", "hora_fim": "12:00"})
    assert resp.status_code == 404


# ---------- bloqueios ----------

def test_bloqueio_criar_loja_inteira_e_formatos(client, headers_admin):
    resp = client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05 08:00", "data_hora_fim": "2026-01-05 12:00", "motivo": "Feriado",
    })
    assert resp.status_code == 201
    assert resp.json()["profissional_id"] is None  # loja inteira
    assert resp.json()["agendamentos_afetados"] == []

    # formato com 'T' ou com segundos -> 422
    assert client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05T08:00", "data_hora_fim": "2026-01-05 12:00"}).status_code == 422
    assert client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05 08:00:00", "data_hora_fim": "2026-01-05 12:00"}).status_code == 422
    # fim <= inicio -> 422
    assert client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05 12:00", "data_hora_fim": "2026-01-05 08:00"}).status_code == 422
    # profissional inexistente -> 404
    assert client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": 999, "data_hora_inicio": "2026-01-05 08:00", "data_hora_fim": "2026-01-05 12:00"}).status_code == 404


def test_bloqueio_agendamentos_afetados_nao_cancela(client, db, headers_admin, dados_basicos):
    """Bloqueio lista os agendamentos sobrepostos e NAO cancela nada"""
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    resp = client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": dados_basicos.veterinario.id,
        "data_hora_inicio": "2026-01-05 09:00",
        "data_hora_fim": "2026-01-05 10:00",
    })
    assert resp.status_code == 201
    assert resp.json()["agendamentos_afetados"] == [ag.id]
    # o agendamento continua 'agendado' (nada foi cancelado)
    assert db.query(Agendamentos).filter(Agendamentos.id == ag.id).one().status == "agendado"

    # bloqueio que apenas toca o agendamento (fim == inicio dele) nao conta
    resp = client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": dados_basicos.veterinario.id,
        "data_hora_inicio": "2026-01-05 08:00",
        "data_hora_fim": "2026-01-05 09:00",
    })
    assert resp.json()["agendamentos_afetados"] == []

    # agendamento cancelado nao entra na lista
    cancelar_agendamento(db, ag.id)
    resp = client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": dados_basicos.veterinario.id,
        "data_hora_inicio": "2026-01-05 09:00",
        "data_hora_fim": "2026-01-05 10:00",
    })
    assert resp.json()["agendamentos_afetados"] == []


def test_bloqueio_de_um_prof_nao_afeta_agendamento_de_outro(client, db, headers_admin, dados_basicos):
    """Bloqueio so do profissional A lista apenas o agendamento de A, nao o de B no mesmo horario"""
    vet2 = _add_vet2(db, dados_basicos)
    ag1, ag2 = _dois_agendamentos_mesmo_horario(db, dados_basicos, vet2)

    resp = client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": dados_basicos.veterinario.id,  # so o vet (A)
        "data_hora_inicio": "2026-01-05 09:00",
        "data_hora_fim": "2026-01-05 10:00",
    })
    assert resp.status_code == 201
    assert resp.json()["agendamentos_afetados"] == [ag1.id]


def test_bloqueio_da_loja_inteira_afeta_os_dois(client, db, headers_admin, dados_basicos):
    """Bloqueio sem profissional_id (loja inteira) lista os agendamentos dos dois profissionais"""
    vet2 = _add_vet2(db, dados_basicos)
    ag1, ag2 = _dois_agendamentos_mesmo_horario(db, dados_basicos, vet2)

    resp = client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05 09:00",
        "data_hora_fim": "2026-01-05 10:00",
    })
    assert resp.status_code == 201
    assert resp.json()["agendamentos_afetados"] == sorted([ag1.id, ag2.id])


def test_bloqueio_listar_filtros_e_remover(client, headers_admin):
    b1 = client.post("/bloqueios", headers=headers_admin, json={
        "data_hora_inicio": "2026-01-05 08:00", "data_hora_fim": "2026-01-05 12:00"}).json()
    p = _criar_prof(client, headers_admin).json()
    client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": p["id"],
        "data_hora_inicio": "2026-01-06 08:00", "data_hora_fim": "2026-01-06 12:00"})

    assert len(client.get("/bloqueios", headers=headers_admin).json()) == 2
    assert len(client.get(f"/bloqueios?profissional_id={p['id']}", headers=headers_admin).json()) == 1
    assert len(client.get("/bloqueios?a_partir_de=2026-01-06", headers=headers_admin).json()) == 1
    # a_partir_de invalido (nao e date) -> 422
    assert client.get("/bloqueios?a_partir_de=abc", headers=headers_admin).status_code == 422

    assert client.delete(f"/bloqueios/{b1['id']}", headers=headers_admin).status_code == 204
    assert client.delete(f"/bloqueios/{b1['id']}", headers=headers_admin).status_code == 404


# ---------- integracao com a agenda ----------

def test_integracao_api_ate_horarios_livres_e_bloqueio(client, db, headers_admin):
    """Criando servico+prof+vinculo+expediente pela API, a agenda calcula os horarios;
    um bloqueio criado pela API remove o horario correspondente"""
    s = _criar_servico(client, headers_admin, nome="Consulta nova", duracao=30).json()
    p = _criar_prof(client, headers_admin, nome="Dra. Nova").json()
    client.post(f"/profissionais/{p['id']}/servicos", headers=headers_admin, json={"servico_id": s["id"]})
    for dia in range(5):  # segunda a sexta, 08:00-12:00 e 14:00-18:00
        client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                    json={"dia_semana": dia, "hora_inicio": "08:00", "hora_fim": "12:00"})
        client.post(f"/profissionais/{p['id']}/expediente", headers=headers_admin,
                    json={"dia_semana": dia, "hora_inicio": "14:00", "hora_fim": "18:00"})

    horarios = listar_horarios_livres(db, s["id"], SEGUNDA, AGORA)
    assert len(horarios) == 16  # 8 de manha + 8 de tarde
    assert horarios[0].inicio == "2026-01-05 08:00"
    assert horarios[0].profissional_ids == [p["id"]]

    # bloqueio de 09:00-10:00 do profissional tira 09:00 e 09:30 da listagem
    client.post("/bloqueios", headers=headers_admin, json={
        "profissional_id": p["id"],
        "data_hora_inicio": "2026-01-05 09:00",
        "data_hora_fim": "2026-01-05 10:00",
    })
    inicios = [h.inicio for h in listar_horarios_livres(db, s["id"], SEGUNDA, AGORA)]
    assert len(inicios) == 14
    assert "2026-01-05 09:00" not in inicios and "2026-01-05 09:30" not in inicios


# ---------- seguranca ----------

def test_sem_token_401(client):
    assert client.get("/servicos").status_code == 401
    assert client.get("/bloqueios").status_code == 401


def test_atendente_403_em_cada_grupo(client, headers_atendente):
    assert client.get("/servicos", headers=headers_atendente).status_code == 403
    assert client.get("/profissionais", headers=headers_atendente).status_code == 403
    assert client.get("/profissionais/1/expediente", headers=headers_atendente).status_code == 403
    assert client.get("/bloqueios", headers=headers_atendente).status_code == 403
