"""
Testes de app/whatsapp/cliente_evolution.py com httpx.MockTransport:
nenhuma chamada sai para a Evolution de verdade.
"""

import json

import httpx
import pytest

from app.whatsapp import cliente_evolution
from app.whatsapp.cliente_evolution import ErroEnvioWhatsApp, enviar_texto

TEL = "5511900000001"


@pytest.fixture(autouse=True)
def config_falsa(monkeypatch):
    """URL, chave e instancia falsas (nunca as do .env)."""
    monkeypatch.setattr(cliente_evolution.config, "evolution_api_url", "https://evo.teste/")
    monkeypatch.setattr(cliente_evolution.config, "evolution_api_key", "chave-falsa")
    # Com "/" no nome: sem o quote() a barra viraria outro trecho da rota
    monkeypatch.setattr(cliente_evolution.config, "evolution_instancia_nome", "minha/instancia")


def transporte(*respostas):
    """MockTransport que devolve as respostas em ordem e guarda as requisicoes."""
    fila = list(respostas)
    pedidos = []

    def responder(request: httpx.Request):
        pedidos.append(request)
        r = fila.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    t = httpx.MockTransport(responder)
    t.pedidos = pedidos
    return t


def test_envia_rota_cabecalho_e_corpo_certos():
    t = transporte(httpx.Response(201, json={"key": {"id": "X"}}))
    enviar_texto(TEL, "Eco: oi", transporte=t, pausa=0)
    (pedido,) = t.pedidos
    assert pedido.method == "POST"
    assert str(pedido.url) == "https://evo.teste/message/sendText/minha%2Finstancia"
    assert pedido.headers["apikey"] == "chave-falsa"
    assert json.loads(pedido.content) == {"number": TEL, "text": "Eco: oi"}


def test_200_tambem_e_sucesso():
    t = transporte(httpx.Response(200, json={}))
    enviar_texto(TEL, "oi", transporte=t, pausa=0)
    assert len(t.pedidos) == 1


def test_erro_5xx_tenta_de_novo_e_consegue():
    t = transporte(httpx.Response(503), httpx.Response(201, json={}))
    enviar_texto(TEL, "oi", transporte=t, pausa=0)
    assert len(t.pedidos) == 2


def test_timeout_tenta_de_novo_e_consegue():
    t = transporte(httpx.ReadTimeout("lento"), httpx.Response(201, json={}))
    enviar_texto(TEL, "oi", transporte=t, pausa=0)
    assert len(t.pedidos) == 2


def test_desiste_depois_de_2_tentativas():
    t = transporte(httpx.Response(500), httpx.Response(502), httpx.Response(201))
    with pytest.raises(ErroEnvioWhatsApp, match="2 tentativas: HTTP 502"):
        enviar_texto(TEL, "oi", transporte=t, pausa=0)
    assert len(t.pedidos) == 2


def test_conexao_recusada_duas_vezes_levanta_erro():
    t = transporte(httpx.ConnectError("recusada"), httpx.ConnectError("recusada"))
    with pytest.raises(ErroEnvioWhatsApp, match="ConnectError"):
        enviar_texto(TEL, "oi", transporte=t, pausa=0)


def test_erro_4xx_nao_repete():
    t = transporte(httpx.Response(401), httpx.Response(201))
    with pytest.raises(ErroEnvioWhatsApp, match="HTTP 401"):
        enviar_texto(TEL, "oi", transporte=t, pausa=0)
    assert len(t.pedidos) == 1


def test_mensagem_de_erro_nao_contem_telefone_nem_corpo_da_resposta():
    t = transporte(httpx.Response(400, json={"erro": f"numero {TEL} invalido"}))
    with pytest.raises(ErroEnvioWhatsApp) as info:
        enviar_texto(TEL, "texto secreto", transporte=t, pausa=0)
    assert TEL not in str(info.value)
    assert "secreto" not in str(info.value)


def test_pausa_entre_tentativas(monkeypatch):
    pausas = []
    monkeypatch.setattr(cliente_evolution.time, "sleep", pausas.append)
    t = transporte(httpx.Response(500), httpx.Response(500))
    with pytest.raises(ErroEnvioWhatsApp):
        enviar_texto(TEL, "oi", transporte=t, pausa=0.5)
    assert pausas == [0.5]  # pausa so ENTRE tentativas, nao depois da ultima
