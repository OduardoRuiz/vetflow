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
    nome_suspeito,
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


@pytest.mark.parametrize("saudacao", [
    "Oi", "oi", "OI!", "Oiii", "Olá", "ola!", "Opa", "eai", "Hello", "bom dia", "Boa tarde", "boa noite",
    "tudo bem", "Oi, tudo bem?", "sim", "Não", "ok", "menu", "obrigado", "quero agendar",
])
def test_saudacao_nao_vira_nome(saudacao):
    """Bug real: o tutor mandou "Oi" de novo e o bot respondeu "Prazer, Oi!"."""
    assert validar_nome(saudacao) is None


@pytest.mark.parametrize("nome", ["Oiara", "Olavo", "Dia Maria", "Bom Jesus", "Ana Boa", "Joao Oi Silva", "Tudor", "李雷"])
def test_nome_que_so_parece_saudacao_continua_valendo(nome):
    assert validar_nome(nome) == nome


# ---------- cadastro (numero desconhecido) ----------

@pytest.mark.parametrize("nome", ["Pão de batata", "Maria da Silva", "João Pedro Silva", "Ana 123", "Ana@", "R2D2",
                                  "Ana  de  Souza"])
def test_nome_suspeito(nome):
    assert nome_suspeito(nome) is True


@pytest.mark.parametrize("nome", ["Maria", "Ana Paula", "Ana-Maria", "D'Avila", "José", "Jô", "Pedro Jr.", "李雷"])
def test_nome_comum_nao_e_suspeito(nome):
    assert nome_suspeito(nome) is False


def _ate_confirmar_nome(db, nome="Pão de batata"):
    enviar(db, TEL_NOVO, "oi")
    return enviar(db, TEL_NOVO, nome)


def test_nome_suspeito_pede_confirmacao_e_com_sim_segue_o_cadastro(db):
    r = _ate_confirmar_nome(db)
    assert r == f"Posso te chamar de *Pão de batata*? {PEDIDO_SIM_NAO}"
    assert etapa(db, TEL_NOVO) == "cadastro_confirmar_nome" and db.query(Clientes).count() == 0
    r = enviar(db, TEL_NOVO, "sim")  # sem IA: conversar=nao_deve_chamar
    assert "Prazer, Pão!" in r and PEDIDO_SIM_NAO in r and etapa(db, TEL_NOVO) == "cadastro_consentimento"
    enviar(db, TEL_NOVO, "sim")
    assert db.query(Clientes).one().nome == "Pão de batata"


def test_nome_suspeito_com_nao_pergunta_o_nome_de_novo(db):
    _ate_confirmar_nome(db)
    assert enviar(db, TEL_NOVO, "não") == "Tudo bem! Então como você se chama?"
    assert etapa(db, TEL_NOVO) == "cadastro_nome" and db.query(Clientes).count() == 0
    assert "Prazer, Maria!" in enviar(db, TEL_NOVO, "Maria")


def test_nome_suspeito_e_o_tutor_manda_outro_nome(db):
    _ate_confirmar_nome(db)
    r = enviar(db, TEL_NOVO, "Maria")  # nem "sim" nem "nao": e um nome novo
    assert "Prazer, Maria!" in r and etapa(db, TEL_NOVO) == "cadastro_consentimento"


def test_nome_suspeito_e_o_tutor_manda_lixo_nao_guarda_o_nome_antigo(db):
    _ate_confirmar_nome(db)
    assert "Não entendi seu nome" in enviar(db, TEL_NOVO, "oi")
    assert etapa(db, TEL_NOVO) == "cadastro_nome"
    assert "Não entendi seu nome" in enviar(db, TEL_NOVO, "sim")  # o "sim" nao confirma o nome de antes
    assert db.query(Clientes).count() == 0


def test_nome_comum_nao_pede_confirmacao(db):
    enviar(db, TEL_NOVO, "oi")
    r = enviar(db, TEL_NOVO, "Ana Paula")
    assert "Prazer, Ana!" in r and etapa(db, TEL_NOVO) == "cadastro_consentimento"


def test_oi_como_nome_pergunta_de_novo_e_nao_avanca(db):
    enviar(db, TEL_NOVO, "oi")  # o bot pergunta o nome
    r = enviar(db, TEL_NOVO, "Oi")  # o tutor repete a saudacao
    assert "Não entendi seu nome" in r and "Prazer" not in r
    assert etapa(db, TEL_NOVO) == "cadastro_nome"
    assert "Prazer, Maria!" in enviar(db, TEL_NOVO, "Maria")  # um nome de verdade segue o fluxo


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
    enviar(db, tel, "sim", conversar=LLMFalso(texto("Quer agendar algo?")))
    assert db.query(Pets).filter(Pets.nome == "Luna", Pets.cliente_id == dados_basicos.cliente.id).count() == 1


def _pedir_cadastro_de_luna(db, dados_basicos):
    """Deixa a conversa esperando o 'sim' do cadastro da gata Luna."""
    falso = LLMFalso(RespostaLLM(None, [ChamadaFerramenta("c1", "cadastrar_pet",
                                                          {"nome": "Luna", "especie": "gato"})], {}))
    enviar(db, dados_basicos.cliente.telefone, "quero cadastrar minha gata Luna", conversar=falso)


def test_pet_salvo_no_meio_do_agendamento_ja_continua_o_agendamento(db, dados_basicos):
    from app.whatsapp.conversa import AVISO_RETOMAR_PET
    tel = dados_basicos.cliente.telefone
    _pedir_cadastro_de_luna(db, dados_basicos)
    recebido = []

    def llm(mensagens, ferramentas, **opcoes):
        recebido.append([dict(m) for m in mensagens])  # copia: o agente continua a lista
        return RespostaLLM(None, [ChamadaFerramenta("c1", "agendar", {
            "servico": "consulta", "pet": "Luna", "inicio": "2026-11-17 10:00"})], {})

    r = enviar(db, tel, "sim", conversar=llm)
    assert r.startswith("Luna cadastrado(a)! 🐾\n\nConfirma o agendamento?")
    assert "Quer agendar algum serviço?" not in r
    assert recebido[0][-2:] == [{"role": "assistant", "content": "Luna cadastrado(a)! 🐾"},
                                {"role": "user", "content": AVISO_RETOMAR_PET}]
    assert etapa(db, tel) == "confirmar" and db.query(Agendamentos).count() == 0  # espera o "sim"
    assert "Agendado" in enviar(db, tel, "sim")  # o segundo "sim" agenda de verdade, para a Luna
    assert db.query(Agendamentos).one().pet_id == db.query(Pets).filter(Pets.nome == "Luna").one().id


def test_pet_salvo_sem_agendamento_em_andamento(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_cadastro_de_luna(db, dados_basicos)
    r = enviar(db, tel, "sim", conversar=LLMFalso(texto("Quer agendar algum serviço para a Luna?")))
    assert r == "Luna cadastrado(a)! 🐾\n\nQuer agendar algum serviço para a Luna?"
    assert etapa(db, tel) == "livre"


def test_pet_salvo_e_ia_fora_do_ar_mantem_o_texto_de_sempre(db, dados_basicos):
    from app.ia.llm import ErroLLM
    tel = dados_basicos.cliente.telefone
    _pedir_cadastro_de_luna(db, dados_basicos)

    def cai(mensagens, ferramentas, **opcoes):
        raise ErroLLM("fora")
    assert enviar(db, tel, "sim", conversar=cai) == "Luna cadastrado(a)! 🐾 Quer agendar algum serviço?"
    assert db.query(Pets).filter(Pets.nome == "Luna").count() == 1


def test_pet_nao_confirmado_nao_chama_a_ia(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_cadastro_de_luna(db, dados_basicos)
    assert "não cadastrei" in enviar(db, tel, "não")  # conversar=nao_deve_chamar: sem IA
    assert db.query(Pets).filter(Pets.nome == "Luna").count() == 0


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


def test_ia_propoe_cadastrar_pet_que_ja_existe_e_o_bot_segue_sem_duplicar(db, dados_basicos):
    """Bug real (Zeca duplicado): a IA tentou cadastrar de novo; agora a ferramenta recusa e nada fica pendente."""
    tel = dados_basicos.cliente.telefone
    falso = LLMFalso(
        RespostaLLM(None, [ChamadaFerramenta("c1", "cadastrar_pet", {"nome": "Rex", "especie": "cao"})], {}),
        texto("O Rex já está na sua lista! É só me dizer o serviço e o horário."),
    )
    r = enviar(db, tel, "sim", conversar=falso)
    assert r == "O Rex já está na sua lista! É só me dizer o serviço e o horário."
    assert "Confirma o cadastro" not in r and etapa(db, tel) == "livre"
    assert db.query(Pets).filter(Pets.cliente_id == dados_basicos.cliente.id, Pets.nome == "Rex").count() == 1


def test_sim_do_cadastro_quando_o_pet_ja_foi_criado_nao_duplica_e_continua(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    _pedir_cadastro_de_luna(db, dados_basicos)
    db.add(Pets(cliente_id=dados_basicos.cliente.id, nome="Luna", especie="gato"))  # criada por outro canal
    db.commit()
    r = enviar(db, tel, "sim", conversar=LLMFalso(texto("Quer agendar algum serviço para a Luna?")))
    assert r.startswith("Luna já está cadastrado(a)! 🐾")
    assert db.query(Pets).filter(Pets.cliente_id == dados_basicos.cliente.id, Pets.nome == "Luna").count() == 1


# ---------- transbordo: "Falar com um atendente" ----------

from datetime import timedelta

from app.servicos.conversas import ler_dados, obter_ou_criar_conversa, salvar_conversa
from app.servicos.mensagens import registrar_saida
from app.whatsapp.conversa import RESPOSTA_ATENDENTE, pediu_atendente


@pytest.mark.parametrize("texto_tutor", [
    "atendente", "Quero falar com um atendente", "ATENDENTE!", "falar com humano", "uma pessoa humana por favor",
])
def test_pedir_atendente_passa_para_a_equipe_sem_ia(db, dados_basicos, texto_tutor):
    tel = dados_basicos.cliente.telefone
    assert enviar(db, tel, texto_tutor) == RESPOSTA_ATENDENTE
    assert etapa(db, tel) == "humano"


def test_onze_logo_depois_do_menu_chama_atendente(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    registrar_saida(db, tel, "Olá!\n" + agente.MENU, AGORA)
    assert enviar(db, tel, "11") == RESPOSTA_ATENDENTE
    assert etapa(db, tel) == "humano"


def test_onze_sem_menu_antes_vai_para_a_ia(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    registrar_saida(db, tel, "Quantas unidades?", AGORA)
    llm = LLMFalso(texto("Certo, 11 unidades."))
    assert enviar(db, tel, "11", conversar=llm) == "Certo, 11 unidades."
    assert llm.chamadas == 1 and etapa(db, tel) == "livre"


@pytest.mark.parametrize("texto_tutor, ultima, esperado", [
    ("atendente", None, True),
    ("11", "Posso ajudar com:\n1) ...", True),
    ("11", "Quantas unidades?", False),
    ("11", None, False),
    ("o atendente de ontem foi ótimo, quero agendar banho de novo", None, False),  # frase longa: vai para a IA
    ("quero falar com o atendente agora mesmo", None, False),  # 7 palavras
    ("quero falar com o atendente agora", None, True),         # 6 palavras
    ("atendimento", None, False), ("", None, False), (None, None, False),
])
def test_pediu_atendente(texto_tutor, ultima, esperado):
    assert pediu_atendente(texto_tutor, ultima) is esperado


def test_pedir_atendente_descarta_confirmacao_pendente(db, dados_basicos):
    tel = dados_basicos.cliente.telefone
    conversa = obter_ou_criar_conversa(db, tel, AGORA)
    salvar_conversa(db, conversa, "confirmar", {"pendente": {"acao": "agendar", "args": {}}}, AGORA,
                    cliente_id=dados_basicos.cliente.id)
    assert enviar(db, tel, "atendente") == RESPOSTA_ATENDENTE
    conversa = db.query(Conversas).filter(Conversas.telefone == tel).one()
    assert (conversa.etapa, ler_dados(conversa), conversa.cliente_id) == ("humano", {}, dados_basicos.cliente.id)


def _em_atendimento(db, dados_basicos, desde):
    tel = dados_basicos.cliente.telefone
    salvar_conversa(db, obter_ou_criar_conversa(db, tel, desde), "humano", {}, desde,
                    cliente_id=dados_basicos.cliente.id)
    return tel


def test_em_atendimento_o_bot_fica_calado(db, dados_basicos):
    tel = _em_atendimento(db, dados_basicos, AGORA - timedelta(hours=23, minutes=59))
    assert enviar(db, tel, "oi, alguém aí?") is None    # nao_deve_chamar: a IA nao e chamada
    assert enviar(db, tel, "atendente") is None          # nem repete o aviso
    assert etapa(db, tel) == "humano"


def test_depois_de_24h_o_bot_volta(db, dados_basicos):
    tel = _em_atendimento(db, dados_basicos, AGORA - timedelta(hours=24))
    llm = LLMFalso(texto("Oi, Maria! Como posso ajudar?"))
    assert enviar(db, tel, "oi", conversar=llm) == "Oi, Maria! Como posso ajudar?"
    assert llm.chamadas == 1 and etapa(db, tel) == "livre"


def test_parar_funciona_mesmo_em_atendimento(db, dados_basicos):
    tel = _em_atendimento(db, dados_basicos, AGORA)
    assert enviar(db, tel, "parar").startswith("Pronto, não vou mais enviar lembretes")
    assert dados_basicos.cliente.aceita_lembretes == 0
    assert etapa(db, tel) == "humano"


def test_quem_nao_tem_cadastro_nao_pede_atendente(db):
    """Sem cadastro, 'atendente' e tratado pelo fluxo de cadastro (nome), como qualquer texto."""
    assert enviar(db, TEL_NOVO, "atendente") != RESPOSTA_ATENDENTE
    assert etapa(db, TEL_NOVO) != "humano"
