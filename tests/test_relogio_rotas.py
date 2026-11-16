"""
As rotas de login, a checagem do token e o cadastro de cliente pegam o horario
SO em app/relogio.agora_local() (ponto unico). Aqui o relogio e travado com
monkeypatch e conferimos que cada rota usa esse horario, nunca o do sistema.
"""

from datetime import datetime, timedelta

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import relogio
from app.config import config
from app.db import get_db
from app.main import app
from app.seguranca import criar_token
from app.servicos.usuarios import criar_usuario

# Bem longe de hoje: se alguma rota usasse o relogio real, os testes falhariam
AGORA = datetime(2031, 3, 10, 9, 0)


@pytest.fixture
def client(engine):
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
def relogio_em(monkeypatch):
    """Trava o relogio unico no horario pedido."""
    def travar(momento: datetime):
        monkeypatch.setattr(relogio, "agora_local", lambda: momento)
    return travar


@pytest.fixture
def admin(db):
    return criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")


def test_login_usa_o_relogio_unico_no_exp_do_token(client, admin, relogio_em):
    relogio_em(AGORA)
    resp = client.post("/auth/login", data={"username": "admin@petshop.com", "password": "senha123"})
    token = resp.json()["access_token"]
    exp = pyjwt.decode(token, options={"verify_signature": False})["exp"]
    assert exp == int((AGORA + timedelta(minutes=config.jwt_expira_minutos)).timestamp())


def test_checagem_do_token_usa_o_relogio_unico(client, admin, relogio_em):
    token = criar_token(admin.id, "admin", AGORA)
    cabecalho = {"Authorization": f"Bearer {token}"}

    relogio_em(AGORA + timedelta(minutes=1))
    assert client.get("/clientes", headers=cabecalho).status_code == 200

    # Pelo relogio real (2026) este token de 2031 ainda valeria; pelo relogio unico ja expirou
    relogio_em(AGORA + timedelta(minutes=config.jwt_expira_minutos + 1))
    assert client.get("/clientes", headers=cabecalho).status_code == 401


def test_cadastro_de_cliente_grava_consentimento_com_o_relogio_unico(client, admin, relogio_em):
    relogio_em(AGORA)
    cabecalho = {"Authorization": f"Bearer {criar_token(admin.id, 'admin', AGORA)}"}
    resp = client.post("/clientes", headers=cabecalho, json={
        "nome": "Maria", "telefone": "11999990000", "consentimento": True})
    assert resp.status_code == 201
    assert resp.json()["consentimento_lgpd_em"] == "2031-03-10 09:00"
