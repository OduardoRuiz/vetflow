"""
Testes de app/whatsapp/webhook.py: rota POST /webhook/evolution e o
processamento em segundo plano. Banco em memoria (conftest) e enviador falso:
nada sai para a Evolution de verdade.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import relogio
from app.main import app
from app.models import MensagensLog
from app.whatsapp import cliente_evolution, conversa, webhook
from datetime import datetime

TOKEN = "t" * 30
TEL = "5511900000001"


def payload(texto="oi", id_externo="ID-1", from_me=False, message_type="conversation", message=None):
    """Webhook messages.upsert no formato real (numeros falsos)."""
    return {
        "event": "messages.upsert",
        "instance": "instancia-teste",
        "data": {
            "key": {"remoteJid": f"{TEL}@s.whatsapp.net", "remoteJidAlt": f"{TEL}@s.whatsapp.net",
                    "fromMe": from_me, "id": id_externo},
            "pushName": "Fulano",
            "message": message if message is not None else {"conversation": texto},
            "messageType": message_type,
        },
    }


@pytest.fixture
def enviados(engine, monkeypatch):
    """Liga o webhook ao banco em memoria, trava token/relogio e troca o envio por um fake."""
    monkeypatch.setattr(webhook, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(webhook.config, "webhook_token", TOKEN)
    monkeypatch.setattr(relogio, "agora_local", lambda: datetime(2026, 11, 15, 10, 30))
    lista = []
    monkeypatch.setattr(cliente_evolution, "enviar_texto", lambda tel, txt: lista.append((tel, txt)))
    # Conversa falsa: estes testes cobrem o CAMINHO do webhook; a conversa
    # de verdade (cadastro, IA, confirmacao) e testada em test_conversa.py
    monkeypatch.setattr(conversa, "responder_mensagem", resposta_falsa)
    return lista


def resposta_falsa(db, mensagem, agora):
    return f"Eco: {mensagem.texto}" if mensagem.tipo == "texto" else conversa.RESPOSTA_MIDIA


@pytest.fixture
def client(enviados):
    with TestClient(app) as c:
        yield c


def postar(client, corpo, **kwargs):
    kwargs.setdefault("headers", {"apikey": TOKEN})
    return client.post("/webhook/evolution", json=corpo, **kwargs)


def linhas(db):
    return [(m.direcao, m.telefone, m.texto) for m in db.query(MensagensLog).order_by(MensagensLog.id)]


# ---------- rota: token, tamanho, formato ----------

def test_sem_token_401_e_nao_processa(client, enviados, db):
    r = client.post("/webhook/evolution", json=payload())
    assert r.status_code == 401
    assert enviados == [] and linhas(db) == []


def test_token_errado_401(client, enviados):
    assert postar(client, payload(), headers={"apikey": "x" * 30}).status_code == 401
    assert enviados == []


def test_token_na_url_tambem_vale(client, enviados):
    r = client.post(f"/webhook/evolution?token={TOKEN}", json=payload())
    assert r.status_code == 200
    assert enviados == [(TEL, "Eco: oi")]


def test_token_errado_na_url_401(client):
    assert client.post("/webhook/evolution?token=errado", json=payload()).status_code == 401


def test_token_vazio_nunca_e_valido():
    assert webhook.token_valido("", "") is False
    assert webhook.token_valido(None, TOKEN) is False
    assert webhook.token_valido(TOKEN, "") is False
    assert webhook.token_valido(TOKEN, TOKEN) is True


def test_corpo_maior_que_1mb_413(client, enviados):
    grande = b'{"x": "' + b"a" * (1024 * 1024) + b'"}'
    r = client.post("/webhook/evolution", content=grande,
                    headers={"apikey": TOKEN, "content-type": "application/json"})
    assert r.status_code == 413
    assert enviados == []


def test_corpo_no_limite_exato_e_aceito(client):
    preenchimento = 1024 * 1024 - len(b'{"x": ""}')
    corpo = b'{"x": "' + b"a" * preenchimento + b'"}'
    r = client.post("/webhook/evolution", content=corpo,
                    headers={"apikey": TOKEN, "content-type": "application/json"})
    assert r.status_code == 200


def test_json_invalido_422(client, enviados):
    r = client.post("/webhook/evolution", content=b"nao e json",
                    headers={"apikey": TOKEN, "content-type": "application/json"})
    assert r.status_code == 422
    assert enviados == []


def test_json_que_nao_e_objeto_422(client):
    assert postar(client, [1, 2]).status_code == 422


# ---------- processamento em segundo plano ----------

def test_texto_responde_eco_e_grava_entrada_e_saida(client, enviados, db):
    r = postar(client, payload("oi"))
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert enviados == [(TEL, "Eco: oi")]
    assert linhas(db) == [("entrada", TEL, "oi"), ("saida", TEL, "Eco: oi")]
    assert db.query(MensagensLog).first().criado_em == "2026-11-15 10:30"


def test_midia_responde_que_so_entende_texto(client, enviados, db):
    postar(client, payload(message={"audioMessage": {"seconds": 2}}, message_type="audioMessage"))
    assert enviados == [(TEL, conversa.RESPOSTA_MIDIA)]
    assert linhas(db) == [("entrada", TEL, None), ("saida", TEL, conversa.RESPOSTA_MIDIA)]


def test_webhook_repetido_responde_uma_vez_so(client, enviados, db):
    postar(client, payload("oi", id_externo="MESMO"))
    postar(client, payload("oi", id_externo="MESMO"))
    assert enviados == [(TEL, "Eco: oi")]
    assert len(linhas(db)) == 2  # 1 entrada + 1 saida


def test_from_me_nao_responde_nem_grava(client, enviados, db):
    assert postar(client, payload(from_me=True)).status_code == 200
    assert enviados == [] and linhas(db) == []


def test_evento_ignorado_ainda_responde_200(client, enviados, db):
    corpo = payload()
    corpo["event"] = "chats.upsert"
    assert postar(client, corpo).status_code == 200
    assert enviados == [] and linhas(db) == []


def test_falha_no_envio_grava_entrada_mas_nao_saida(client, monkeypatch, db, capsys):
    def falhar(tel, txt):
        raise cliente_evolution.ErroEnvioWhatsApp("Falha no envio apos 2 tentativas: HTTP 500")
    monkeypatch.setattr(cliente_evolution, "enviar_texto", falhar)
    assert postar(client, payload("oi")).status_code == 200
    assert linhas(db) == [("entrada", TEL, "oi")]
    assert "falha ao responder" in capsys.readouterr().out


def test_terminal_nao_mostra_telefone_texto_nem_nome(client, capsys):
    postar(client, payload("texto secreto"))
    postar(client, payload(from_me=True))
    saida = capsys.readouterr().out
    assert "[webhook] respondida (texto)" in saida
    assert "[webhook] ignorada: enviada_pelo_bot" in saida
    for proibido in (TEL, "secreto", "Fulano"):
        assert proibido not in saida


def test_conversa_recebe_a_mensagem_interpretada_e_o_relogio(client, monkeypatch):
    recebidos = []
    monkeypatch.setattr(conversa, "responder_mensagem",
                        lambda db, msg, agora: recebidos.append((msg, agora)) or "ok")
    postar(client, payload("oi"))
    (msg, agora), = recebidos
    assert (msg.telefone, msg.texto, msg.id_externo) == (TEL, "oi", "ID-1")
    assert agora == datetime(2026, 11, 15, 10, 30)


def test_rota_de_captura_da_4a_nao_existe_mais(client):
    assert postar(client, payload(), headers={"apikey": TOKEN}).status_code == 200
    r = client.post("/webhook/captura", json=payload(), headers={"apikey": TOKEN})
    assert r.status_code == 404


def test_resposta_none_nao_envia_nem_grava_saida(client, enviados, monkeypatch, db, capsys):
    """Conversa com um atendente: o bot nao responde, so a entrada fica gravada."""
    monkeypatch.setattr(conversa, "responder_mensagem", lambda db, msg, agora: None)
    assert postar(client, payload("oi")).status_code == 200
    assert enviados == []
    assert linhas(db) == [("entrada", TEL, "oi")]
    assert "em atendimento humano" in capsys.readouterr().out
