"""
Testes da rota temporaria /webhook/captura (Etapa 4A).

Usam um FastAPI so com o router da captura (nao depende de HABILITAR_CAPTURA
no .env), a pasta temporaria do pytest (tmp_path) no lugar de capturas/ e um
token e um relogio fixos via monkeypatch.
"""

import json
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import relogio
from app.config import Config
from app.whatsapp import captura

TOKEN = "t" * 30
PAYLOAD = {"event": "messages.upsert", "data": {"pushName": "Fulano", "numero": "5511988887777"}}


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    """Troca a pasta capturas/ real pela pasta temporaria do teste."""
    monkeypatch.setattr(captura, "PASTA_CAPTURAS", tmp_path)
    return tmp_path


@pytest.fixture
def client(pasta, monkeypatch):
    """TestClient com so o router da captura, token e relogio fixos."""
    monkeypatch.setattr(captura.config, "webhook_token", TOKEN)
    monkeypatch.setattr(relogio, "agora_local", lambda: datetime(2026, 11, 15, 10, 30, 0))
    app = FastAPI()
    app.include_router(captura.router)
    with TestClient(app) as c:
        yield c


def test_sem_token_401_e_nao_salva(client, pasta):
    resposta = client.post("/webhook/captura", json=PAYLOAD)
    assert resposta.status_code == 401
    assert list(pasta.iterdir()) == []


def test_token_errado_no_cabecalho_401(client, pasta):
    resposta = client.post("/webhook/captura", json=PAYLOAD, headers={"apikey": "x" * 30})
    assert resposta.status_code == 401
    assert list(pasta.iterdir()) == []


def test_token_errado_na_url_401(client):
    resposta = client.post("/webhook/captura?token=errado", json=PAYLOAD)
    assert resposta.status_code == 401


def test_token_certo_no_cabecalho_salva_o_json(client, pasta):
    resposta = client.post("/webhook/captura", json=PAYLOAD, headers={"apikey": TOKEN})
    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True}
    arquivos = list(pasta.glob("webhook_*.json"))
    assert [a.name for a in arquivos] == ["webhook_20261115_103000_001.json"]
    assert json.loads(arquivos[0].read_text(encoding="utf-8")) == PAYLOAD


def test_token_certo_na_url_salva(client, pasta):
    resposta = client.post(f"/webhook/captura?token={TOKEN}", json=PAYLOAD)
    assert resposta.status_code == 200
    assert len(list(pasta.glob("webhook_*.json"))) == 1


def test_token_vazio_nunca_e_valido():
    assert captura.token_valido("", "") is False
    assert captura.token_valido(None, TOKEN) is False
    assert captura.token_valido(TOKEN, "") is False
    assert captura.token_valido(TOKEN, TOKEN) is True


def test_corpo_maior_que_200kb_413_e_nao_salva(client, pasta):
    grande = b'{"x": "' + b"a" * (200 * 1024) + b'"}'
    resposta = client.post(
        "/webhook/captura",
        content=grande,
        headers={"apikey": TOKEN, "content-type": "application/json"},
    )
    assert resposta.status_code == 413
    assert list(pasta.iterdir()) == []


def test_corpo_no_limite_exato_e_aceito(client, pasta):
    preenchimento = 200 * 1024 - len(b'{"x": ""}')
    corpo = b'{"x": "' + b"a" * preenchimento + b'"}'
    assert len(corpo) == 200 * 1024
    resposta = client.post(
        "/webhook/captura",
        content=corpo,
        headers={"apikey": TOKEN, "content-type": "application/json"},
    )
    assert resposta.status_code == 200


def test_json_que_nao_e_objeto_422(client, pasta):
    resposta = client.post("/webhook/captura", json=[1, 2, 3], headers={"apikey": TOKEN})
    assert resposta.status_code == 422
    assert list(pasta.iterdir()) == []


def test_json_invalido_422_e_nao_salva(client, pasta):
    resposta = client.post(
        "/webhook/captura",
        content=b"isso nao e json",
        headers={"apikey": TOKEN, "content-type": "application/json"},
    )
    assert resposta.status_code == 422
    assert list(pasta.iterdir()) == []


def test_mantem_so_as_20_capturas_mais_recentes(client, pasta):
    for _ in range(25):
        assert client.post("/webhook/captura", json=PAYLOAD, headers={"apikey": TOKEN}).status_code == 200
    nomes = sorted(a.name for a in pasta.glob("webhook_*.json"))
    assert len(nomes) == 20
    # as 5 mais antigas (001 a 005) foram apagadas
    assert nomes[0] == "webhook_20261115_103000_006.json"
    assert nomes[-1] == "webhook_20261115_103000_025.json"


def test_terminal_mostra_so_evento_e_chaves(client, capsys):
    client.post("/webhook/captura", json=PAYLOAD, headers={"apikey": TOKEN})
    saida = capsys.readouterr().out
    assert "event=messages.upsert" in saida
    assert "['data', 'event']" in saida
    assert "Fulano" not in saida
    assert "5511988887777" not in saida


def test_webhook_token_curto_impede_o_app_de_subir(monkeypatch):
    monkeypatch.delenv("WEBHOOK_TOKEN", raising=False)
    with pytest.raises(ValidationError):
        Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 23)


def test_webhook_token_ausente_impede_o_app_de_subir(monkeypatch):
    monkeypatch.delenv("WEBHOOK_TOKEN", raising=False)
    with pytest.raises(ValidationError):
        Config(_env_file=None, jwt_segredo="j" * 32)


def test_webhook_token_com_24_caracteres_e_aceito(monkeypatch):
    monkeypatch.delenv("WEBHOOK_TOKEN", raising=False)
    cfg = Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 24)
    assert cfg.webhook_token == "w" * 24


def test_captura_desligada_por_padrao(monkeypatch):
    monkeypatch.delenv("HABILITAR_CAPTURA", raising=False)
    cfg = Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 24)
    assert cfg.habilitar_captura is False
