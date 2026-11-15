"""Testes das regras de app/config.py (sem ler o .env real)."""

import pytest
from pydantic import ValidationError

from app.config import Config


@pytest.fixture(autouse=True)
def sem_variaveis_do_sistema(monkeypatch):
    """Garante que so os valores passados no teste sao usados."""
    for nome in ("WEBHOOK_TOKEN", "JWT_SEGREDO"):
        monkeypatch.delenv(nome, raising=False)


def test_webhook_token_com_23_caracteres_impede_o_app_de_subir():
    with pytest.raises(ValidationError):
        Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 23)


def test_webhook_token_ausente_impede_o_app_de_subir():
    with pytest.raises(ValidationError):
        Config(_env_file=None, jwt_segredo="j" * 32)


def test_webhook_token_com_24_caracteres_e_aceito():
    cfg = Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 24)
    assert cfg.webhook_token == "w" * 24


def test_jwt_segredo_ausente_impede_o_app_de_subir():
    with pytest.raises(ValidationError):
        Config(_env_file=None, webhook_token="w" * 24)


def test_variavel_desconhecida_impede_o_app_de_subir():
    """extra="forbid": um nome errado no .env (ex.: ABILITAR_CAPTURA) e detectado."""
    with pytest.raises(ValidationError):
        Config(_env_file=None, jwt_segredo="j" * 32, webhook_token="w" * 24, abilitar_captura="1")
