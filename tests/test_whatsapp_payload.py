"""
Testes de app/whatsapp/payload.py com JSON no formato das capturas reais da
Etapa 4A (Evolution v2.3.7), com numeros e textos FALSOS.
"""

import copy

import pytest

from app.whatsapp.payload import (
    LIMITE_TEXTO,
    MensagemIgnorada,
    MensagemRecebida,
    interpretar_webhook,
)

TEL = "5511900000001"
JID = f"{TEL}@s.whatsapp.net"


def payload(message=None, message_type="conversation", **chave):
    """Monta um webhook messages.upsert parecido com o real."""
    key = {"remoteJid": JID, "remoteJidAlt": JID, "fromMe": False,
           "id": "ABCDEF0123456789ABCDEF", "participant": "", "addressingMode": "lid"}
    key.update(chave)
    return {
        "event": "messages.upsert",
        "instance": "instancia-teste",
        "data": {
            "key": key,
            "pushName": "Fulano",
            "status": "DELIVERY_ACK",
            "message": {"conversation": "oi"} if message is None else message,
            "messageType": message_type,
            "messageTimestamp": 1794754061,
            "source": "web",
        },
        "sender": "5511900000099@s.whatsapp.net",
        "apikey": "segredo-que-nao-deve-ser-usado",
    }


def test_texto_simples():
    r = interpretar_webhook(payload())
    assert r == MensagemRecebida("ABCDEF0123456789ABCDEF", TEL, "texto", "oi")


def test_texto_e_limpo_de_espacos():
    r = interpretar_webhook(payload({"conversation": "  oi  "}))
    assert r.texto == "oi"


def test_texto_longo_e_cortado_no_limite():
    r = interpretar_webhook(payload({"conversation": "a" * (LIMITE_TEXTO + 50)}))
    assert len(r.texto) == LIMITE_TEXTO


def test_extended_text_message():
    r = interpretar_webhook(payload({"extendedTextMessage": {"text": "ola"}}, "extendedTextMessage"))
    assert r == MensagemRecebida("ABCDEF0123456789ABCDEF", TEL, "texto", "ola")


def test_resposta_citando_vem_como_conversation():
    p = payload({"conversation": "sim"})
    p["data"]["contextInfo"] = {"quotedMessage": {"conversation": "pergunta"}, "stanzaId": "X"}
    assert interpretar_webhook(p).texto == "sim"


@pytest.mark.parametrize("tipo", ["imageMessage", "audioMessage", "videoMessage",
                                  "documentMessage", "stickerMessage"])
def test_midia_vira_tipo_midia_sem_texto(tipo):
    r = interpretar_webhook(payload({tipo: {"url": "x"}}, tipo))
    assert r == MensagemRecebida("ABCDEF0123456789ABCDEF", TEL, "midia", None)


def test_foto_com_legenda_continua_midia():
    r = interpretar_webhook(payload({"imageMessage": {"caption": "meu cachorro"}}, "imageMessage"))
    assert r.tipo == "midia"


def test_reacao_e_ignorada_em_silencio():
    r = interpretar_webhook(payload({"reactionMessage": {"text": "👍"}}, "reactionMessage"))
    assert r == MensagemIgnorada("tipo_nao_tratado")


def test_texto_vazio_sem_midia_e_ignorado():
    assert interpretar_webhook(payload({"conversation": "   "})) == MensagemIgnorada("tipo_nao_tratado")


def test_message_nulo_e_ignorado():
    p = payload()
    p["data"]["message"] = None
    assert interpretar_webhook(p) == MensagemIgnorada("tipo_nao_tratado")


def test_from_me_e_ignorada():
    assert interpretar_webhook(payload(fromMe=True)) == MensagemIgnorada("enviada_pelo_bot")


def test_grupo_e_ignorado():
    p = payload(remoteJid="120363000000000000@g.us", remoteJidAlt=None,
                participant="123456789012345@lid", participantAlt=JID)
    assert interpretar_webhook(p) == MensagemIgnorada("grupo")


def test_status_broadcast_e_ignorado():
    p = payload(remoteJid="status@broadcast", remoteJidAlt=None)
    assert interpretar_webhook(p) == MensagemIgnorada("status_ou_lista")


def test_evento_diferente_e_ignorado():
    p = payload()
    p["event"] = "chats.upsert"
    assert interpretar_webhook(p) == MensagemIgnorada("evento_ignorado")


def test_sem_event_e_ignorado():
    assert interpretar_webhook({"data": {}}) == MensagemIgnorada("evento_ignorado")


def test_payload_sem_key_e_invalido():
    p = payload()
    del p["data"]["key"]
    assert interpretar_webhook(p) == MensagemIgnorada("payload_invalido")


def test_payload_sem_id_e_invalido():
    p = payload()
    del p["data"]["key"]["id"]
    assert interpretar_webhook(p) == MensagemIgnorada("payload_invalido")


def test_payload_sem_from_me_e_invalido():
    """Sem fromMe nao da para saber se foi o bot: nao responde (evita loop)."""
    p = payload()
    del p["data"]["key"]["fromMe"]
    assert interpretar_webhook(p) == MensagemIgnorada("payload_invalido")


def test_so_lid_sem_numero_nao_adivinha():
    p = payload(remoteJid="123456789012345@lid", remoteJidAlt=None)
    assert interpretar_webhook(p) == MensagemIgnorada("sem_telefone")


def test_lid_no_remote_jid_usa_o_alt_com_numero():
    p = payload(remoteJid="123456789012345@lid", remoteJidAlt=JID)
    assert interpretar_webhook(p).telefone == TEL


def test_remote_jid_tem_prioridade_sobre_o_alt():
    p = payload(remoteJidAlt="5511900000002@s.whatsapp.net")
    assert interpretar_webhook(p).telefone == TEL


def test_numero_estrangeiro_e_ignorado():
    p = payload(remoteJid="14155550100@s.whatsapp.net", remoteJidAlt=None)
    assert interpretar_webhook(p) == MensagemIgnorada("telefone_invalido")


@pytest.mark.parametrize("numero", [
    "5511900001",        # 10 digitos comecando em 55 (normalizar_telefone poria outro 55)
    "55119000001",       # 11 digitos
    "55119000000011",    # 14 digitos
    "5511A00000001",     # nao e so digito
    "4915112345678",     # 13 digitos, mas estrangeiro (Alemanha, DDI 49)
    "351912345678",      # 12 digitos, estrangeiro (Portugal, DDI 351)
])
def test_numero_fora_do_formato_brasileiro_completo_e_ignorado(numero):
    p = payload(remoteJid=f"{numero}@s.whatsapp.net", remoteJidAlt=None)
    assert interpretar_webhook(p) == MensagemIgnorada("telefone_invalido")


def test_numero_de_12_digitos_e_aceito():
    p = payload(remoteJid="551190000001@s.whatsapp.net", remoteJidAlt=None)
    assert interpretar_webhook(p).telefone == "551190000001"


def test_nao_usa_sender_nem_apikey_do_corpo():
    original = payload()
    p = copy.deepcopy(original)
    p["sender"] = "5599999999999@s.whatsapp.net"
    assert interpretar_webhook(p) == interpretar_webhook(original)


def test_motivos_nao_contem_telefone():
    for p in (payload(fromMe=True), payload(remoteJid="120363000000000000@g.us")):
        assert TEL not in interpretar_webhook(p).motivo
