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

    def __call__(self, mensagens, ferramentas, **opcoes):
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
    # bug real: pedia licenca em loop em vez de chamar pedir_produto
    ("Temos Tapete por R$ 69,90! 😊\n\nPosso prosseguir com o pedido?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Vou prosseguir com o pedido de entrega, ok?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Podemos seguir?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Posso  continuar com o agendamento?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Posso fechar o pedido?", agente.AVISO_CONFIRMACAO_FALSA),
    ("Posso finalizar?", agente.AVISO_CONFIRMACAO_FALSA),
])
def test_aviso_para_textos_que_fingem_acao(texto_llm, aviso):
    assert agente.aviso_para(texto_llm) == aviso


@pytest.mark.parametrize("texto_llm", [
    "Seu banho está agendado para terça, 17/11 às 08:00.",   # listagem legitima
    "*Banho* do Rex — terça, 17/11 às 08:00 (agendado ✅)",
    "Você tem 1 agendamento: Banho do Rex (status agendado).",
    "Quer que eu cancele o banho de terça?",
    "Posso agendar um banho para o Rex. Que horário prefere?",
    "Posso ajudar com mais alguma coisa?",
    "Quer seguir com entrega ou retirada?",
    "O veterinário aprovou continuar o tratamento.",   # "vou" dentro de "aprovou" nao conta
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


@pytest.mark.parametrize("texto_llm", [
    "Vou verificar os horários. (Hoje é 2026-12-03, quinta-feira).",   # o bug real
    "No dia 2026-12-04 temos horário.", "2026-12-04", "Às 2026-12-04 10:00", "Dia:2026-12-04.",
])
def test_aviso_para_data_no_formato_de_computador(texto_llm):
    assert agente.aviso_para(texto_llm) == agente.AVISO_DATA_CRUA


@pytest.mark.parametrize("texto_llm", [
    "No dia *04/12/2026* tem horário.", "Para amanhã (04/12)?", "Hoje não tem mais horário.",
    "Ligue (11) 99999-1234.", "Pedido 20261204 pronto?", "Código 12026-12-041 ok",  # sem formato de data
    "Código 12026-12-04 ok", "Código 2026-12-041 ok",  # colado em outro numero: nao e uma data
    "Vence em 04-12-26.",  # outro formato (dd-mm-aa), nao e AAAA-MM-DD
])
def test_aviso_para_datas_normais_passam(texto_llm):
    assert agente.aviso_para(texto_llm) is None


def test_data_crua_e_reescrita_sem_obrigar_ferramenta(ctx):
    opcoes = []

    class Espiao(LLMFalso):
        def __call__(self, mensagens, ferramentas, **kw):
            opcoes.append(kw)
            return super().__call__(mensagens, ferramentas)

    falso = Espiao(texto("Hoje é 2026-12-03, quinta-feira. Para qual data?"), texto("Para qual dia? Hoje ou amanhã?"))
    r = rodar(ctx, falso)
    assert r.texto == "Para qual dia? Hoje ou amanhã?"  # o texto com a data crua nunca chega ao tutor
    assert falso.chamadas[1][-1] == {"role": "user", "content": agente.AVISO_DATA_CRUA}
    assert opcoes == [{}, {}]  # diferente de uma confirmacao falsa: aqui nao obriga a ferramenta


def test_llm_insistindo_na_data_crua_cai_no_menu(ctx):
    r = rodar(ctx, LLMFalso(*[texto("Hoje é 2026-12-03.") for _ in range(MAX_RODADAS)]))
    assert r.texto == MENU


def test_prompt_manda_nao_dizer_a_data_de_hoje():
    texto = agente.montar_prompt_sistema("VetFlow", "Ana", datetime(2026, 12, 3, 9, 0))
    assert "NUNCA diga ao tutor que dia é hoje" in texto and "NUNCA escreva datas como 2026-12-03" in texto


# ---------- montar_mensagens ----------

def test_montar_mensagens_mapeia_papeis():
    m = montar_mensagens("S", [("entrada", "oi"), ("saida", "olá"), ("entrada", "quero agendar")])
    assert m == [{"role": "system", "content": "S"}, {"role": "user", "content": "oi"},
                 {"role": "assistant", "content": "olá"}, {"role": "user", "content": "quero agendar"}]


def test_montar_mensagens_junta_seguidas_do_mesmo_lado():
    m = montar_mensagens("S", [("entrada", "oi"), ("entrada", "tudo bem?")])
    assert m[1:] == [{"role": "user", "content": "oi\ntudo bem?"}]


def test_montar_mensagens_esconde_resumos_do_sistema_do_llm():
    """Bug real: o LLM copiava o formato dos resumos do codigo em vez de chamar a ferramenta."""
    resumo = "Confirma o pedido?\n• 1x Golden\nResponda somente *sim* ou *não*."
    m = montar_mensagens("S", [("entrada", "quero golden"), ("saida", resumo), ("entrada", "sim"),
                               ("saida", "Pedido #1 feito! ✅")])
    assert m[1:] == [{"role": "user", "content": "quero golden\nsim"},
                     {"role": "assistant", "content": "Pedido #1 feito! ✅"}]


def test_lembrete_da_rotina_tambem_fica_fora_do_historico():
    lembrete = "Oi, Maria! Está na hora de repor...\nFaço o pedido? Responda somente *sim* ou *não*."
    assert montar_mensagens("S", [("saida", lembrete), ("entrada", "oi")])[1:] == [{"role": "user", "content": "oi"}]


def test_depois_de_barrar_a_proxima_chamada_obriga_ferramenta(ctx):
    opcoes = []

    class Espiao(LLMFalso):
        def __call__(self, mensagens, ferramentas, **kw):
            opcoes.append(kw)
            return super().__call__(mensagens, ferramentas)

    rodar(ctx, Espiao(texto("Confirma o pedido?"), texto("Qual produto você quer?")))
    assert opcoes == [{}, {"forcar_ferramenta": True}]


def test_montar_mensagens_descarta_resposta_do_bot_antes_do_tutor():
    m = montar_mensagens("S", [("saida", "Confirma?"), ("entrada", "oi")])
    assert m[1:] == [{"role": "user", "content": "oi"}]


# ---------- numero do menu vira o pedido da opcao ----------

def test_menu_tem_as_11_opcoes_numeradas():
    assert "7) Comprar ração, areia e higiene" in MENU and "9) Meus pedidos" in MENU
    assert "10) Endereço, horário e contato da clínica" in MENU
    assert "11) Falar com um atendente" in MENU and "12)" not in MENU
    assert MENU.startswith(agente.INICIO_MENU)


@pytest.mark.parametrize("texto, esperado", [
    ("7", "Quero comprar produtos. Quais vocês têm?"),
    (" 9 ", "Quais são os meus pedidos da loja?"),
    ("1)", "Quais serviços vocês têm e quanto custam?"),
    ("9.", "Quais são os meus pedidos da loja?"),
    ("10", "Qual o endereço, o horário de funcionamento e o contato da clínica?"),
    ("11", "Quero falar com um atendente."),
    ("0", None), ("12", None), ("²", None), ("7 areias", None), ("", None),
])
def test_opcao_do_menu(texto, esperado):
    assert agente.opcao_do_menu(texto) == esperado


def test_numero_logo_depois_do_menu_vira_a_opcao():
    m = montar_mensagens("S", [("entrada", "oi"), ("saida", "Olá!\n" + MENU), ("entrada", "7")])
    assert m[-1] == {"role": "user", "content": "Quero comprar produtos. Quais vocês têm?"}


def test_numero_sem_menu_antes_fica_como_esta():
    """'4' respondendo 'quantas unidades?' e quantidade, nao opcao do menu."""
    m = montar_mensagens("S", [("entrada", "quero areia"), ("saida", "Quantas unidades?"), ("entrada", "4")])
    assert m[-1] == {"role": "user", "content": "4"}


def test_prompt_cita_meus_pedidos_e_nao_escolher_entrega():
    texto = agente.montar_prompt_sistema("VetFlow", "Ana", datetime(2026, 11, 16, 9, 0))
    assert "meus_pedidos" in texto and "nunca escolha pelo tutor" in texto


def test_prompt_manda_usar_informacoes_clinica_e_pronto_socorro_na_emergencia():
    texto = agente.montar_prompt_sistema("VetFlow", "Ana", datetime(2026, 11, 16, 9, 0))
    assert "use informacoes_clinica" in texto and "diga que não tem essa informação" in texto
    assert "pronto-socorro veterinário 24h" in texto and "sem indicar nenhum" in texto
    assert "procurar a clínica" not in texto


def test_ferramentas_recebem_o_que_o_tutor_escreveu(ctx, monkeypatch):
    """O agente injeta no Contexto as mensagens do tutor (e so as dele)."""
    vistos = []
    monkeypatch.setattr(agente, "executar_ferramenta",
                        lambda nome, args, c: vistos.append(c.textos_tutor) or {"ok": True})
    falso = LLMFalso(RespostaLLM(None, [ChamadaFerramenta("c1", "listar_servicos", {})], {}), texto("ok"))
    rodar(ctx, falso, historico=[("entrada", "cep 01214000"), ("saida", "numero 999?"), ("entrada", "498")])
    assert vistos == ["cep 01214000\n498"]


def test_extras_vao_no_fim_das_mensagens(ctx):
    falso = LLMFalso(texto("ok"))
    responder(ctx, "Maria", "Clinica", [("entrada", "oi")], conversar=falso,
              extras=[{"role": "user", "content": "[aviso do sistema] teste"}])
    assert falso.chamadas[0][-1] == {"role": "user", "content": "[aviso do sistema] teste"}
