"""
Testes de app/whatsapp/conversa.py: cadastro com LGPD, confirmacao sim/nao e
passagem para a IA (LLM falso). Banco em memoria do conftest.
"""

from datetime import datetime

import pytest

from app.ia import agente
from app.ia.ferramentas import PEDIDO_SIM_NAO
from app.ia.llm import ChamadaFerramenta, RespostaLLM
from app.models import Agendamentos, Clientes, Conversas, Pets
from app.servicos.mensagens import registrar_entrada
from app.whatsapp.conversa import (
    RESPOSTA_INATIVO,
    RESPOSTA_MIDIA,
    classificar_sim_nao,
    responder_mensagem,
    validar_nome,
)
from app.whatsapp.payload import MensagemRecebida

AGORA = datetime(2026, 11, 16, 8, 0)
TEL_NOVO = "5511900000077"


class LLMFalso:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = 0

    def __call__(self, mensagens, ferramentas, **opcoes):
        self.chamadas += 1
        return self.respostas.pop(0)


def texto(t):
    return RespostaLLM(t, [], {"role": "assistant", "content": t})


def nao_deve_chamar(mensagens, ferramentas):
    raise AssertionError("o LLM nao deveria ser chamado")


_contador = iter(range(10_000))


def enviar(db, telefone, conteudo, conversar=nao_deve_chamar, tipo="texto"):
    """Simula o webhook: grava a entrada (como o webhook faz) e pede a resposta."""
    msg = MensagemRecebida(f"ID{next(_contador)}", telefone, tipo, conteudo if tipo == "texto" else None)
    registrar_entrada(db, msg.id_externo, telefone, msg.texto, AGORA)
    return responder_mensagem(db, msg, AGORA, conversar=conversar)


def etapa(db, telefone):
    return db.query(Conversas).filter(Conversas.telefone == telefone).one().etapa


# ---------- regras simples ----------

@pytest.mark.parametrize("entrada,esperado", [
    ("sim", "sim"), ("Sim!", "sim"), ("SIM", "sim"), ("s", "sim"), (" sim. ", "sim"),
    ("não", "nao"), ("Nao", "nao"), ("NÃO!!", "nao"), ("n", "nao"),
    ("sim, pode", None), ("talvez", None), ("", None), (None, None), ("simm", None), ("👍", None),
])
def test_classificar_sim_nao(entrada, esperado):
    assert classificar_sim_nao(entrada) == esperado


@pytest.mark.parametrize("entrada,esperado", [
    ("Maria", "Maria"), ("  Maria   da  Silva ", "Maria da Silva"), ("Jo", "Jo"),
    ("a", None), ("12", None), ("", None), (None, None), ("x" * 61, None),
])
def test_validar_nome(entrada, esperado):
    assert validar_nome(entrada) == esperado


# ---------- cadastro (numero desconhecido) ----------

def test_cadastro_completo_com_consentimento(db):
    r1 = enviar(db, TEL_NOVO, "oi")
    assert "Como você se chama" in r1 and etapa(db, TEL_NOVO) == "cadastro_nome"
    r2 = enviar(db, TEL_NOVO, "Ana Souza")
    assert "Prazer, Ana" in r2 and PEDIDO_SIM_NAO in r2 and etapa(db, TEL_NOVO) == "cadastro_consentimento"
    assert db.query(Clientes).filter(Clientes.telefone == TEL_NOVO).first() is None
    r3 = enviar(db, TEL_NOVO, "sim")
    assert "Prontinho, Ana" in r3 and agente.MENU in r3
    cliente = db.query(Clientes).filter(Clientes.telefone == TEL_NOVO).one()
    assert (cliente.nome, cliente.consentimento_lgpd_em) == ("Ana Souza", "2026-11-16 08:00")
    conversa = db.query(Conversas).filter(Conversas.telefone == TEL_NOVO).one()
    assert (conversa.etapa, conversa.cliente_id) == ("livre", cliente.id)


def test_cadastro_sem_consentimento_nao_cria_cliente(db):
    enviar(db, TEL_NOVO, "oi")
    enviar(db, TEL_NOVO, "Ana")
    r = enviar(db, TEL_NOVO, "não")
    assert "Sem a autorização" in r and etapa(db, TEL_NOVO) == "inicio"
    assert db.query(Clientes).filter(Clientes.telefone == TEL_NOVO).count() == 0


def test_consentimento_com_resposta_diferente_pede_sim_ou_nao(db):
    enviar(db, TEL_NOVO, "oi")
    enviar(db, TEL_NOVO, "Ana")
    assert enviar(db, TEL_NOVO, "pode ser") == PEDIDO_SIM_NAO
    assert etapa(db, TEL_NOVO) == "cadastro_consentimento"


def test_nome_invalido_pede_de_novo(db):
    enviar(db, TEL_NOVO, "oi")
    assert "Não entendi seu nome" in enviar(db, TEL_NOVO, "1")
    assert etapa(db, TEL_NOVO) == "cadastro_nome"


def test_midia_no_meio_do_cadastro(db):
    enviar(db, TEL_NOVO, "oi")
    assert enviar(db, TEL_NOVO, None, tipo="midia") == RESPOSTA_MIDIA
    assert etapa(db, TEL_NOVO) == "cadastro_nome"


def test_midia_como_primeira_mensagem_comeca_o_cadastro(db):
    assert "Como você se chama" in enviar(db, TEL_NOVO, None, tipo="midia")


def test_cadastro_nao_usa_o_llm(db):
    for t in ("oi", "Ana", "sim"):
        enviar(db, TEL_NOVO, t, conversar=nao_deve_chamar)


# ---------- cliente cadastrado ----------

def test_cliente_inativo(db, dados_basicos):
    dados_basicos.cliente.ativo = 0
    db.commit()
    assert enviar(db, dados_basicos.cliente.telefone, "oi") == RESPOSTA_INATIVO


def test_cliente_midia(db, dados_basicos):
    assert enviar(db, dados_basicos.cliente.telefone, None, tipo="midia") == RESPOSTA_MIDIA


def test_cliente_texto_vai_para_a_ia_com_historico(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    recebido = []

    def falso(mensagens, ferramentas):
        recebido.append(mensagens)
        return texto("Olá, Maria! Como posso ajudar?")

    assert enviar(db, tel, "bom dia", conversar=falso) == "Olá, Maria! Como posso ajudar?"
    assert recebido[0][-1] == {"role": "user", "content": "bom dia"}
    assert "Tutor: Maria" in recebido[0][0]["content"]
    conversa = db.query(Conversas).filter(Conversas.telefone == tel).one()
    assert (conversa.etapa, conversa.cliente_id) == ("livre", dados_basicos.cliente.id)


def _pedir_agendamento(db, dados_basicos):
    c = dados_basicos
    falso = LLMFalso(RespostaLLM(None, [ChamadaFerramenta("c1", "agendar", {
        "servico": "consulta", "pet": "Rex", "inicio": "2026-11-17 10:00"})], {}))
    return enviar(db, c.cliente.telefone, "quero consulta pro Rex amanhã às 10", conversar=falso)


def test_acao_fica_pendente_ate_o_sim(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    resumo = _pedir_agendamento(db, dados_basicos)
    assert resumo.startswith("Confirma o agendamento?") and etapa(db, tel) == "confirmar"
    assert db.query(Agendamentos).count() == 0

    r = enviar(db, tel, "sim")
    assert "Agendado" in r
    assert db.query(Agendamentos).one().origem == "whatsapp"
    assert etapa(db, tel) == "livre"


def test_nao_descarta_a_acao(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_agendamento(db, dados_basicos)
    assert "não agendei" in enviar(db, tel, "não")
    assert db.query(Agendamentos).count() == 0 and etapa(db, tel) == "livre"


def test_resposta_ambigua_na_confirmacao_nao_executa_nem_chama_llm(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_agendamento(db, dados_basicos)
    assert enviar(db, tel, "sim, pode ser", conversar=nao_deve_chamar) == PEDIDO_SIM_NAO
    assert db.query(Agendamentos).count() == 0 and etapa(db, tel) == "confirmar"


def test_sim_repetido_nao_executa_duas_vezes(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_agendamento(db, dados_basicos)
    enviar(db, tel, "sim")
    falso = LLMFalso(texto("Posso ajudar em algo mais?"))
    enviar(db, tel, "sim", conversar=falso)  # agora esta "livre": vai para a IA
    assert db.query(Agendamentos).count() == 1 and falso.chamadas == 1


def test_cadastrar_pet_pelo_bot(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    falso = LLMFalso(RespostaLLM(None, [ChamadaFerramenta("c1", "cadastrar_pet",
                                                          {"nome": "Luna", "especie": "gato"})], {}))
    assert "Confirma o cadastro do pet?" in enviar(db, tel, "quero cadastrar minha gata Luna", conversar=falso)
    enviar(db, tel, "sim")
    assert db.query(Pets).filter(Pets.nome == "Luna", Pets.cliente_id == dados_basicos.cliente.id).count() == 1


def test_sim_sem_acao_pendente_nunca_vira_cancelamento_falso(db, dados_basicos):
    """Bug real: a IA escreveu a confirmacao sozinha e, no 'sim', respondeu 'Cancelado!' sem cancelar."""
    from app.servicos.agenda import criar_agendamento
    c = dados_basicos
    tel = c.cliente.telefone
    ag = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    mentira = texto("Cancelado! 😢 Rex não vai mais à consulta.")
    r = enviar(db, tel, "sim", conversar=LLMFalso(*[mentira] * agente.MAX_RODADAS))
    assert "Cancelado" not in r and r == agente.MENU
    assert db.get(Agendamentos, ag.id).status == "agendado"


def test_cliente_cadastrado_pelo_painel_nao_passa_pelo_cadastro(db, dados_basicos):
    r = enviar(db, dados_basicos.cliente.telefone, "oi", conversar=LLMFalso(texto("Oi, Maria!")))
    assert r == "Oi, Maria!"
