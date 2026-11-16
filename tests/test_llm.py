"""Testes de app/ia/llm.py com httpx.MockTransport (nenhuma chamada real a Mistral)."""

import json

import httpx
import pytest

from app.ia import llm
from app.ia.llm import ChamadaFerramenta, ErroLLM, conversar, interpretar_resposta

MENSAGENS = [{"role": "system", "content": "regras"}, {"role": "user", "content": "oi"}]
FERRAMENTAS = [{"type": "function", "function": {"name": "listar_servicos", "parameters": {}}}]


@pytest.fixture(autouse=True)
def config_falsa(monkeypatch):
    monkeypatch.setattr(llm.config, "llm_url", "https://llm.teste/v1/")
    monkeypatch.setattr(llm.config, "llm_modelo", "modelo-teste")
    monkeypatch.setattr(llm.config, "mistral_api_key", "chave-falsa")


def transporte(*respostas):
    fila, pedidos = list(respostas), []

    def responder(request):
        pedidos.append(request)
        r = fila.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    t = httpx.MockTransport(responder)
    t.pedidos = pedidos
    return t


def ok_texto(texto="Olá!"):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": texto}}]})


def ok_ferramenta(argumentos='{"servico_id": 1, "data": "2026-11-17"}'):
    return httpx.Response(200, json={"choices": [{"message": {
        "role": "assistant", "content": "",
        "tool_calls": [{"id": "abc123xyz", "type": "function",
                        "function": {"name": "ver_horarios_livres", "arguments": argumentos}}],
    }}]})


def test_envia_url_autorizacao_modelo_mensagens_e_ferramentas():
    t = transporte(ok_texto())
    conversar(MENSAGENS, FERRAMENTAS, transporte=t, pausa=0)
    (pedido,) = t.pedidos
    assert str(pedido.url) == "https://llm.teste/v1/chat/completions"
    assert pedido.headers["authorization"] == "Bearer chave-falsa"
    corpo = json.loads(pedido.content)
    assert corpo["model"] == "modelo-teste"
    assert corpo["messages"] == MENSAGENS
    assert corpo["tools"] == FERRAMENTAS
    assert corpo["tool_choice"] == "auto"
    assert corpo["temperature"] == llm.TEMPERATURA


def test_forcar_ferramenta_manda_tool_choice_any():
    t = transporte(ok_texto())
    conversar(MENSAGENS, FERRAMENTAS, transporte=t, pausa=0, forcar_ferramenta=True)
    assert json.loads(t.pedidos[0].content)["tool_choice"] == "any"


def test_sem_ferramentas_nao_manda_tools():
    t = transporte(ok_texto())
    conversar(MENSAGENS, [], transporte=t, pausa=0)
    corpo = json.loads(t.pedidos[0].content)
    assert "tools" not in corpo and "tool_choice" not in corpo


def test_sem_chave_nao_manda_authorization(monkeypatch):
    monkeypatch.setattr(llm.config, "mistral_api_key", "")
    t = transporte(ok_texto())
    conversar(MENSAGENS, [], transporte=t, pausa=0)
    assert "authorization" not in t.pedidos[0].headers


def test_resposta_de_texto():
    r = conversar(MENSAGENS, FERRAMENTAS, transporte=transporte(ok_texto("  Olá!  ")), pausa=0)
    assert r.texto == "Olá!" and r.chamadas == []


def test_resposta_com_ferramenta_e_argumentos_em_texto_json():
    r = conversar(MENSAGENS, FERRAMENTAS, transporte=transporte(ok_ferramenta()), pausa=0)
    assert r.texto is None
    assert r.chamadas == [ChamadaFerramenta("abc123xyz", "ver_horarios_livres",
                                            {"servico_id": 1, "data": "2026-11-17"})]
    assert r.mensagem_assistente["role"] == "assistant"
    assert r.mensagem_assistente["tool_calls"][0]["id"] == "abc123xyz"


def test_argumentos_ja_como_dict():
    r = interpretar_resposta({"choices": [{"message": {"tool_calls": [
        {"id": "a1", "function": {"name": "f", "arguments": {"x": 1}}}]}}]})
    assert r.chamadas[0].argumentos == {"x": 1}


@pytest.mark.parametrize("bruto", ["isso nao e json", "[1, 2]", None, 42])
def test_argumentos_invalidos_viram_dict_vazio(bruto):
    r = interpretar_resposta({"choices": [{"message": {"tool_calls": [
        {"id": "a1", "function": {"name": "f", "arguments": bruto}}]}}]})
    assert r.chamadas[0].argumentos == {}


@pytest.mark.parametrize("corpo", [{}, {"choices": []}, {"choices": [{}]}, {"choices": [{"message": "x"}]}])
def test_formato_inesperado_levanta_erro(corpo):
    with pytest.raises(ErroLLM):
        interpretar_resposta(corpo)


def test_chamada_sem_id_ou_nome_levanta_erro():
    with pytest.raises(ErroLLM):
        interpretar_resposta({"choices": [{"message": {"tool_calls": [{"function": {"name": "f"}}]}}]})
    with pytest.raises(ErroLLM):
        interpretar_resposta({"choices": [{"message": {"tool_calls": [{"id": "a", "function": {}}]}}]})


def test_resposta_que_nao_e_json_levanta_erro():
    with pytest.raises(ErroLLM, match="nao e JSON"):
        conversar(MENSAGENS, [], transporte=transporte(httpx.Response(200, text="<html>")), pausa=0)


def test_429_tenta_de_novo():
    t = transporte(httpx.Response(429), ok_texto())
    assert conversar(MENSAGENS, [], transporte=t, pausa=0).texto == "Olá!"
    assert len(t.pedidos) == 2


def test_5xx_e_timeout_tentam_de_novo_e_desistem_em_2():
    t = transporte(httpx.Response(503), httpx.ReadTimeout("lento"), ok_texto())
    with pytest.raises(ErroLLM, match="2 tentativas: ReadTimeout"):
        conversar(MENSAGENS, [], transporte=t, pausa=0)
    assert len(t.pedidos) == 2


def test_4xx_nao_repete_e_nao_vaza_corpo():
    t = transporte(httpx.Response(401, json={"erro": "chave chave-falsa invalida"}), ok_texto())
    with pytest.raises(ErroLLM, match="HTTP 401") as info:
        conversar(MENSAGENS, [], transporte=t, pausa=0)
    assert len(t.pedidos) == 1
    assert "chave-falsa" not in str(info.value)


def test_pausa_so_entre_tentativas(monkeypatch):
    pausas = []
    monkeypatch.setattr(llm.time, "sleep", pausas.append)
    with pytest.raises(ErroLLM):
        conversar(MENSAGENS, [], transporte=transporte(httpx.Response(500), httpx.Response(500)), pausa=0.5)
    assert pausas == [0.5]
