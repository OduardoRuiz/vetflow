"""
Testes de app/ia/agente.py com um LLM FALSO que devolve respostas roteirizadas
e guarda o que recebeu. Nenhuma chamada real a Mistral.
"""

from datetime import datetime

import pytest

from app.ia import agente
from app.ia.agente import MAX_RODADAS, MENU, RESPOSTA_FALHA_LLM, montar_mensagens, responder
from app.ia.ferramentas import Contexto
from app.ia.llm import ChamadaFerramenta, ErroLLM, RespostaLLM
from app.models import Agendamentos

AGORA = datetime(2026, 11, 16, 8, 0)


class LLMFalso:
    """Devolve as respostas em ordem e grava as mensagens de cada chamada."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, mensagens, ferramentas):
        self.chamadas.append([dict(m) for m in mensagens])
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def texto(t):
    return RespostaLLM(t, [], {"role": "assistant", "content": t})


def ferramenta(nome, args, id_="call00001"):
    return RespostaLLM(None, [ChamadaFerramenta(id_, nome, args)],
                       {"role": "assistant", "content": "", "tool_calls": [{"id": id_}]})


@pytest.fixture
def ctx(db, dados_basicos):
    return Contexto(db=db, cliente_id=dados_basicos.cliente.id, agora=AGORA)


def rodar(ctx, llm_falso, historico=(("entrada", "oi"),)):
    return responder(ctx, "Maria", "Clinica Teste", list(historico), conversar=llm_falso)


def test_resposta_de_texto_simples(ctx):
    falso = LLMFalso(texto("Olá, Maria!"))
    r = rodar(ctx, falso)
    assert r.texto == "Olá, Maria!" and r.pendente is None


def test_prompt_tem_nome_estabelecimento_tutor_e_data(ctx):
    falso = LLMFalso(texto("ok"))
    rodar(ctx, falso)
    sistema = falso.chamadas[0][0]
    assert sistema["role"] == "system"
    for trecho in ("Clinica Teste", "Tutor: Maria", "segunda, 2026-11-16 08:00"):
        assert trecho in sistema["content"]


def test_nunca_envia_telefone_ao_llm(ctx, dados_basicos):
    falso = LLMFalso(texto("ok"))
    rodar(ctx, falso)
    assert dados_basicos.cliente.telefone not in str(falso.chamadas)


def test_ferramenta_de_leitura_volta_para_o_llm(ctx, dados_basicos):
    falso = LLMFalso(ferramenta("listar_servicos", {}), texto("Temos consulta e banho."))
    r = rodar(ctx, falso)
    assert r.texto == "Temos consulta e banho."
    segunda = falso.chamadas[1]
    assert segunda[-2]["role"] == "assistant" and segunda[-2]["tool_calls"]
    resultado = segunda[-1]
    assert (resultado["role"], resultado["tool_call_id"], resultado["name"]) == ("tool", "call00001", "listar_servicos")
    assert "Consulta veterinaria" in resultado["content"] and '"ok": true' in resultado["content"]


def test_acao_valida_para_e_devolve_pendente_sem_gravar(db, ctx, dados_basicos):
    c = dados_basicos
    falso = LLMFalso(ferramenta("agendar", {"servico": "consulta", "pet": "Rex", "inicio": "2026-11-17 10:00"}))
    r = rodar(ctx, falso)
    assert r.pendente["acao"] == "agendar"
    assert r.texto.startswith("Confirma o agendamento?")
    assert len(falso.chamadas) == 1  # parou: nao chamou o LLM de novo
    assert db.query(Agendamentos).count() == 0


def test_acao_invalida_volta_o_erro_para_o_llm(ctx, dados_basicos):
    c = dados_basicos
    falso = LLMFalso(
        ferramenta("agendar", {"servico": "consulta", "pet": "Rex", "inicio": "2026-11-17 13:00"}),
        texto("Esse horário não está livre. Que tal 14:00?"),
    )
    r = rodar(ctx, falso)
    assert r.pendente is None and "14:00" in r.texto
    assert '"ok": false' in falso.chamadas[1][-1]["content"]


def test_llm_tentando_passar_cliente_id_e_recusado(ctx):
    falso = LLMFalso(ferramenta("listar_pets", {"cliente_id": 999}), texto("ok"))
    rodar(ctx, falso)
    assert "cliente_id" in falso.chamadas[1][-1]["content"]


def test_limite_de_rodadas_cai_no_menu(ctx):
    falso = LLMFalso(*[ferramenta("listar_servicos", {}) for _ in range(MAX_RODADAS)])
    r = rodar(ctx, falso)
    assert r.texto == MENU and len(falso.chamadas) == MAX_RODADAS


def test_resposta_vazia_vira_menu(ctx):
    assert rodar(ctx, LLMFalso(RespostaLLM(None, [], {}))).texto == MENU


def test_falha_do_llm_vira_mensagem_amigavel(ctx, capsys):
    r = rodar(ctx, LLMFalso(ErroLLM("LLM falhou apos 2 tentativas: HTTP 503")))
    assert r.texto == RESPOSTA_FALHA_LLM and r.pendente is None
    assert "[ia] falha no LLM" in capsys.readouterr().out


def test_falha_do_llm_na_segunda_rodada(ctx):
    r = rodar(ctx, LLMFalso(ferramenta("listar_servicos", {}), ErroLLM("x")))
    assert r.texto == RESPOSTA_FALHA_LLM


def test_historico_limitado_as_ultimas_mensagens(ctx):
    historico = [("entrada", f"msg {i}") if i % 2 == 0 else ("saida", f"resp {i}") for i in range(30)]
    falso = LLMFalso(texto("ok"))
    rodar(ctx, falso, historico)
    enviados = falso.chamadas[0][1:]
    assert len(enviados) <= agente.LIMITE_HISTORICO
    assert "msg 0" not in str(enviados) and "resp 29" in str(enviados)


# ---------- trava: o LLM nao pode fingir uma acao (bug real do cancelamento) ----------

@pytest.mark.parametrize("texto_llm,aviso", [
    ("Confirma o cancelamento?\n• Banho do Rex\nResponda somente *sim* ou *não*.", agente.AVISO_CONFIRMACAO_FALSA),
    ("Confirma o agendamento? Banho terça 8h", agente.AVISO_CONFIRMACAO_FALSA),
    ("Vou cancelar o agendamento de amanhã às 08:00 para o Rex. Confirma? 😢", agente.AVISO_CONFIRMACAO_FALSA),
    ("Você confirma o banho às 8h?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Cancelado! 😢 Rex não vai tomar banho.", agente.AVISO_ACAO_FALSA),
    ("Pronto, seu banho foi agendado para terça.", agente.AVISO_ACAO_FALSA),
    ("Agendamento cancelado com sucesso.", agente.AVISO_ACAO_FALSA),
    ("Thor cadastrado!", agente.AVISO_ACAO_FALSA),
    ("Responda somente sim ou não para eu cancelar.", agente.AVISO_CONFIRMACAO_FALSA),
    ("Ficou marcado para amanhã!", agente.AVISO_ACAO_FALSA),
])
def test_aviso_para_textos_que_fingem_acao(texto_llm, aviso):
    assert agente.aviso_para(texto_llm) == aviso


@pytest.mark.parametrize("texto_llm", [
    "Seu banho está agendado para terça, 17/11 às 08:00.",   # listagem legitima
    "*Banho* do Rex — terça, 17/11 às 08:00 (agendado ✅)",
    "Você tem 1 agendamento: Banho do Rex (status agendado).",
    "Quer que eu cancele o banho de terça?",
    "Posso agendar um banho para o Rex. Que horário prefere?",
    "",
    None,
])
def test_aviso_para_textos_normais(texto_llm):
    assert agente.aviso_para(texto_llm) is None


def test_confirmacao_falsa_e_barrada_e_o_llm_chama_a_ferramenta(db, ctx, dados_basicos, capsys):
    from app.servicos.agenda import criar_agendamento
    c = dados_basicos
    criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    falso = LLMFalso(
        texto("Confirma o cancelamento?\n• Consulta do Rex\nResponda somente *sim* ou *não*."),
        ferramenta("cancelar_agendamento", {"inicio": "2026-11-17 10:00"}),
    )
    r = rodar(ctx, falso)
    assert r.pendente["acao"] == "cancelar_agendamento"           # agora com acao pendente de verdade
    assert falso.chamadas[1][-1] == {"role": "user", "content": agente.AVISO_CONFIRMACAO_FALSA}
    assert "[ia] resposta barrada" in capsys.readouterr().out


def test_llm_insistindo_em_mentir_cai_no_menu_e_nunca_chega_ao_tutor(ctx):
    mentira = "Cancelado! 😢 Se precisar remarcar, é só chamar."
    r = rodar(ctx, LLMFalso(*[texto(mentira) for _ in range(MAX_RODADAS)]))
    assert r.texto == MENU and r.pendente is None


# ---------- montar_mensagens ----------

def test_montar_mensagens_mapeia_papeis():
    m = montar_mensagens("S", [("entrada", "oi"), ("saida", "olá"), ("entrada", "quero agendar")])
    assert m == [{"role": "system", "content": "S"}, {"role": "user", "content": "oi"},
                 {"role": "assistant", "content": "olá"}, {"role": "user", "content": "quero agendar"}]


def test_montar_mensagens_junta_seguidas_do_mesmo_lado():
    m = montar_mensagens("S", [("entrada", "oi"), ("entrada", "tudo bem?")])
    assert m[1:] == [{"role": "user", "content": "oi\ntudo bem?"}]


def test_montar_mensagens_descarta_resposta_do_bot_antes_do_tutor():
    m = montar_mensagens("S", [("saida", "Confirma?"), ("entrada", "oi")])
    assert m[1:] == [{"role": "user", "content": "oi"}]
