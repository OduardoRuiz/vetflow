"""Consulta de CEP (app/cep.py) com uma BrasilAPI FALSA (httpx.MockTransport)."""

import httpx
import pytest

from app import cep

# O conftest troca cep.consultar_cep por um falso durante cada teste; guardamos
# a funcao REAL agora (na importacao, antes de qualquer fixture rodar).
consultar_cep = cep.consultar_cep

RESPOSTA_OK = {"cep": "01216011", "state": "SP", "city": "São Paulo", "neighborhood": "Campos Elíseos",
               "street": "Alameda Barão de Piracicaba", "service": "viacep"}


def transporte(status=200, corpo=None, texto=None, urls=None):
    def responder(request: httpx.Request) -> httpx.Response:
        if urls is not None:
            urls.append(str(request.url))
        if texto is not None:
            return httpx.Response(status, text=texto)
        return httpx.Response(status, json=corpo if corpo is not None else RESPOSTA_OK)
    return httpx.MockTransport(responder)


@pytest.mark.parametrize("texto, esperado", [
    ("01216-011", "01216011"), ("01216011", "01216011"), (" 01.216-011 ", "01216011"),
    ("1216011", None), ("012160110", None), ("", None), (None, None),
])
def test_limpar_cep(texto, esperado):
    assert cep.limpar_cep(texto) == esperado


def test_cep_encontrado_vira_endereco(monkeypatch):
    from app.config import config
    monkeypatch.setattr(config, "cep_api_url", "https://cep.teste/api/cep/v1/")
    urls = []
    r = consultar_cep("01216-011", transporte=transporte(urls=urls))
    assert urls == ["https://cep.teste/api/cep/v1/01216011"]  # so os digitos, uma barra
    assert (r.cep, r.rua, r.bairro, r.cidade, r.uf) == (
        "01216011", "Alameda Barão de Piracicaba", "Campos Elíseos", "São Paulo", "SP")


def test_cep_de_cidade_sem_rua():
    corpo = {**RESPOSTA_OK, "street": "", "neighborhood": None}
    r = consultar_cep("01216011", transporte=transporte(corpo=corpo))
    assert (r.rua, r.bairro, r.cidade) == (None, None, "São Paulo")


@pytest.mark.parametrize("kwargs", [
    {"status": 404, "corpo": {"message": "nao encontrado"}},
    {"status": 404},                                              # erro HTTP mesmo com corpo "bonito"
    {"status": 400, "corpo": {"message": "invalido"}},
    {"status": 500, "corpo": {"message": "erro"}},
    {"texto": "isto nao e json"},
    {"corpo": {"street": "R"}},                                   # sem cidade/UF
    {"corpo": {**RESPOSTA_OK, "state": "Sao Paulo"}},             # UF fora do padrao
    {"corpo": ["lista", "em", "vez", "de", "objeto"]},
])
def test_qualquer_falha_devolve_none(kwargs):
    assert consultar_cep("01216011", transporte=transporte(**kwargs)) is None


def test_api_fora_do_ar_devolve_none():
    def cai(request):
        raise httpx.ConnectError("sem rede")
    assert consultar_cep("01216011", transporte=httpx.MockTransport(cai)) is None


def test_timeout_devolve_none():
    def demora(request):
        raise httpx.ReadTimeout("demorou")
    assert consultar_cep("01216011", transporte=httpx.MockTransport(demora)) is None


def test_cep_invalido_nem_consulta():
    urls = []
    assert consultar_cep("123", transporte=transporte(urls=urls)) is None
    assert urls == []
