"""
Testes de app/ia/ferramentas.py com o banco em memoria e os dados_basicos do
conftest (expediente seg-sex 08-12/14-18). Agora = segunda 16/11/2026 08:00.
O LLM fala por nomes e data/hora; os ids sao resolvidos pelo codigo.
"""

from dataclasses import replace
from datetime import datetime

import pytest

from app.ia.ferramentas import (
    DEFINICOES,
    FERRAMENTAS,
    PEDIDO_SIM_NAO,
    Contexto,
    executar_acao,
    executar_ferramenta,
    formatar_quando,
    formatar_reais,
)
from app.models import Agendamentos, Clientes, Pets, Servicos
from app.servicos.agenda import cancelar_agendamento, criar_agendamento

AGORA = datetime(2026, 11, 16, 8, 0)  # segunda-feira
TERCA_10 = "2026-11-17 10:00"


@pytest.fixture
def ctx(db, dados_basicos):
    return Contexto(db=db, cliente_id=dados_basicos.cliente.id, agora=AGORA)


@pytest.fixture
def outro_cliente(db):
    """Cliente B com um pet, para testar que A nunca mexe nas coisas de B."""
    cliente = Clientes(nome="Bruno", telefone="5511900000002")
    pet = Pets(cliente=cliente, nome="Mimi", especie="gato")
    db.add_all([cliente, pet])
    db.commit()
    return cliente, pet


def agendamento_de(db, cliente, pet, dados, inicio="2026-11-18 09:00", status="agendado"):
    ag = Agendamentos(cliente_id=cliente.id, pet_id=pet.id, servico_id=dados.servico_consulta.id,
                      profissional_id=dados.veterinario.id, data_hora_inicio=inicio,
                      data_hora_fim=inicio[:-5] + "09:30", status=status, origem="painel")
    db.add(ag)
    db.commit()
    return ag


# ---------- formatacao ----------

def test_formatar_quando_e_reais():
    assert formatar_quando(TERCA_10) == "terça, 17/11 às 10:00"
    assert formatar_reais(15000) == "R$ 150,00"
    assert formatar_reais(1205) == "R$ 12,05"


# ---------- leitura (sem ids na saida) ----------

def test_listar_servicos_sem_ids(ctx):
    r = executar_ferramenta("listar_servicos", {}, ctx)
    assert {"nome": "Consulta veterinaria", "duracao_min": 30, "preco": "R$ 150,00"} in r["dados"]
    assert all("id" not in s for s in r["dados"])


def test_listar_pets_so_do_cliente_sem_ids(ctx, outro_cliente):
    r = executar_ferramenta("listar_pets", {}, ctx)
    assert r["dados"] == [{"nome": "Rex", "especie": "cão", "porte": "médio"}]


def test_listar_pets_vazio_avisa(db, outro_cliente):
    cliente, pet = outro_cliente
    pet.ativo = 0
    db.commit()
    r = executar_ferramenta("listar_pets", {}, Contexto(db, cliente.id, AGORA))
    assert r["dados"] == [] and "nao tem pets" in r["mensagem"]


def test_ver_horarios_livres_por_nome(ctx):
    r = executar_ferramenta("ver_horarios_livres", {"servico": "consulta", "data": "2026-11-17"}, ctx)
    assert r["ok"] is True and r["servico"] == "Consulta veterinaria" and r["data"] == "2026-11-17"
    assert r["horarios"][0] == "08:00" and "10:00" in r["horarios"] and "12:00" not in r["horarios"]
    assert "mensagem" not in r


def test_ver_horarios_no_domingo_vem_vazio_com_mensagem(ctx):
    r = executar_ferramenta("ver_horarios_livres", {"servico": "consulta", "data": "2026-11-22"}, ctx)
    assert r["ok"] is True and r["horarios"] == [] and "Nenhum horario" in r["mensagem"]


def test_ver_horarios_com_data_invalida(ctx):
    r = executar_ferramenta("ver_horarios_livres", {"servico": "consulta", "data": "amanha"}, ctx)
    assert r == {"ok": False, "mensagem": "Argumentos invalidos: data"}


def test_ver_horarios_de_servico_inexistente(ctx):
    r = executar_ferramenta("ver_horarios_livres", {"servico": "hotelzinho", "data": "2026-11-17"}, ctx)
    assert r["ok"] is False and "nao encontrado" in r["mensagem"]


def test_meus_agendamentos_so_futuros_ativos_e_do_cliente(db, ctx, dados_basicos, outro_cliente):
    c = dados_basicos
    criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    cancelado = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id,
                                  datetime(2026, 11, 17, 11, 0), AGORA)
    cancelar_agendamento(db, cancelado.id)
    agendamento_de(db, *outro_cliente, c)
    agendamento_de(db, c.cliente, c.pet, c, inicio="2026-11-10 09:00")  # passado

    r = executar_ferramenta("meus_agendamentos", {}, ctx)
    assert r["dados"] == [{"servico": "Consulta veterinaria", "pet": "Rex", "inicio": TERCA_10,
                           "quando": "terça, 17/11 às 10:00", "status": "agendado"}]


def test_meus_agendamentos_vazio_avisa(ctx):
    r = executar_ferramenta("meus_agendamentos", {}, ctx)
    assert r["dados"] == [] and "nao tem agendamentos" in r["mensagem"]


# ---------- validacao e seguranca ----------

def test_ferramenta_desconhecida(ctx):
    assert executar_ferramenta("apagar_tudo", {}, ctx) == {"ok": False, "mensagem": "Ferramenta desconhecida: apagar_tudo"}


@pytest.mark.parametrize("nome,args", [
    ("listar_pets", {"cliente_id": 2}),
    ("meus_agendamentos", {"cliente_id": 2}),
    ("agendar", {"servico": "consulta", "inicio": TERCA_10, "cliente_id": 2}),
    ("cancelar_agendamento", {"inicio": TERCA_10, "cliente_id": 2}),
])
def test_llm_nunca_escolhe_o_cliente(ctx, nome, args):
    r = executar_ferramenta(nome, args, ctx)
    assert r["ok"] is False and "cliente_id" in r["mensagem"]


@pytest.mark.parametrize("args", [
    {"servico_id": 1, "pet_id": 1, "inicio": TERCA_10},   # ids nao sao mais aceitos
    {"servico": "consulta", "pet_id": 1, "inicio": TERCA_10},
])
def test_agendar_nao_aceita_ids_do_llm(ctx, args):
    assert executar_ferramenta("agendar", args, ctx)["ok"] is False


def test_cancelar_nao_aceita_id_do_llm(ctx):
    assert executar_ferramenta("cancelar_agendamento", {"agendamento_id": 1}, ctx)["ok"] is False


def test_mensagem_de_argumento_invalido_nao_traz_o_valor(ctx):
    r = executar_ferramenta("ver_horarios_livres", {"servico": "consulta", "data": "segredo-123"}, ctx)
    assert "segredo-123" not in r["mensagem"]


def test_definicoes_cobrem_todas_as_ferramentas_e_nao_pedem_ids():
    nomes = [d["function"]["name"] for d in DEFINICOES]
    assert sorted(nomes) == sorted(FERRAMENTAS)
    assert all(d["type"] == "function" for d in DEFINICOES)
    assert "_id" not in str(DEFINICOES)


# ---------- agendar (prepara; so grava depois do sim) ----------

def test_agendar_por_nome_prepara_resumo_com_ids_do_codigo(db, ctx, dados_basicos):
    c = dados_basicos
    r = executar_ferramenta("agendar", {"servico": "consulta", "pet": "rex", "inicio": TERCA_10}, ctx)
    assert r["ok"] is True
    assert r["acao_pendente"] == {"acao": "agendar", "args": {
        "servico_id": c.servico_consulta.id, "pet_id": c.pet.id, "inicio": TERCA_10}}
    for trecho in ("Consulta veterinaria", "Rex", "terça, 17/11 às 10:00", "R$ 150,00", PEDIDO_SIM_NAO):
        assert trecho in r["resumo"]
    assert db.query(Agendamentos).count() == 0


def test_bug_real_banho_nao_vira_outro_servico(db, ctx, dados_basicos):
    """Tutor pede 'banho' com 'Banho' e 'Banho e tosa' cadastrados: tem que ser Banho."""
    banho = Servicos(nome="Banho", categoria="estetica", duracao_min=60, preco_centavos=7000)
    db.add(banho)
    db.commit()
    from app.models import ProfissionalServicos
    db.add(ProfissionalServicos(profissional_id=dados_basicos.esteticista.id, servico_id=banho.id))
    db.commit()
    r = executar_ferramenta("agendar", {"servico": "banho", "pet": "Rex", "inicio": TERCA_10}, ctx)
    assert r["acao_pendente"]["args"]["servico_id"] == banho.id
    assert "• Serviço: Banho\n" in r["resumo"]


def test_agendar_sem_pet_usa_o_unico_pet(ctx, dados_basicos):
    r = executar_ferramenta("agendar", {"servico": "consulta", "inicio": TERCA_10}, ctx)
    assert r["acao_pendente"]["args"]["pet_id"] == dados_basicos.pet.id


def test_agendar_servico_inexistente(ctx):
    r = executar_ferramenta("agendar", {"servico": "hotelzinho", "inicio": TERCA_10}, ctx)
    assert r["ok"] is False and "Servicos:" in r["mensagem"]


def test_agendar_horario_ocupado_nao_prepara(db, ctx, dados_basicos):
    c = dados_basicos
    criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    r = executar_ferramenta("agendar", {"servico": "consulta", "inicio": TERCA_10}, ctx)
    assert r["ok"] is False and "nao esta livre para Consulta veterinaria" in r["mensagem"]


def test_agendar_horario_fora_do_expediente(ctx):
    r = executar_ferramenta("agendar", {"servico": "consulta", "inicio": "2026-11-17 13:00"}, ctx)
    assert r["ok"] is False


def test_agendar_pet_de_outro_cliente(ctx, outro_cliente):
    r = executar_ferramenta("agendar", {"servico": "consulta", "pet": "Mimi", "inicio": TERCA_10}, ctx)
    assert r["ok"] is False and "Mimi" in r["mensagem"]


def test_agendar_pet_inativo(db, ctx, dados_basicos):
    dados_basicos.pet.ativo = 0
    db.commit()
    r = executar_ferramenta("agendar", {"servico": "consulta", "pet": "Rex", "inicio": TERCA_10}, ctx)
    assert r["ok"] is False


@pytest.mark.parametrize("inicio", ["2026-11-17", "17/11/2026 10:00", "2026-11-17T10:00"])
def test_agendar_formato_de_inicio_invalido(ctx, inicio):
    r = executar_ferramenta("agendar", {"servico": "consulta", "inicio": inicio}, ctx)
    assert r == {"ok": False, "mensagem": "Argumentos invalidos: inicio"}


def test_executar_agendar_grava_com_origem_whatsapp(db, ctx, dados_basicos):
    c = dados_basicos
    pendente = {"acao": "agendar", "args": {"servico_id": c.servico_consulta.id, "pet_id": c.pet.id,
                                            "inicio": TERCA_10}}
    texto = executar_acao(pendente, ctx)
    assert "Agendado" in texto and "terça, 17/11 às 10:00" in texto
    ag = db.query(Agendamentos).one()
    assert (ag.cliente_id, ag.pet_id, ag.servico_id, ag.data_hora_inicio, ag.origem, ag.status) == (
        c.cliente.id, c.pet.id, c.servico_consulta.id, TERCA_10, "whatsapp", "agendado")


def test_executar_agendar_horario_tomado_depois_da_proposta(db, ctx, dados_basicos):
    c = dados_basicos
    pendente = {"acao": "agendar", "args": {"servico_id": c.servico_consulta.id, "pet_id": c.pet.id,
                                            "inicio": TERCA_10}}
    criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    assert "acabou de ser ocupado" in executar_acao(pendente, ctx)
    assert db.query(Agendamentos).count() == 1


# ---------- cancelar (pela data/hora) ----------

def test_cancelar_pela_data_hora_prepara_e_executa(db, ctx, dados_basicos):
    c = dados_basicos
    ag = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    r = executar_ferramenta("cancelar_agendamento", {"inicio": TERCA_10}, ctx)
    assert r["ok"] is True and r["acao_pendente"]["args"] == {"agendamento_id": ag.id}
    assert "terça, 17/11 às 10:00" in r["resumo"] and PEDIDO_SIM_NAO in r["resumo"]
    assert db.get(Agendamentos, ag.id).status == "agendado"  # preparar nao cancela
    assert "cancelado" in executar_acao(r["acao_pendente"], ctx)
    assert db.get(Agendamentos, ag.id).status == "cancelado"


def test_cancelar_horario_sem_agendamento(ctx):
    r = executar_ferramenta("cancelar_agendamento", {"inicio": TERCA_10}, ctx)
    assert r["ok"] is False and "meus_agendamentos" in r["mensagem"]


def test_cancelar_agendamento_de_outro_cliente_nao_prepara(db, ctx, dados_basicos, outro_cliente):
    agendamento_de(db, *outro_cliente, dados_basicos)
    r = executar_ferramenta("cancelar_agendamento", {"inicio": "2026-11-18 09:00"}, ctx)
    assert r["ok"] is False


def test_cancelar_dois_no_mesmo_horario_pede_o_pet(db, ctx, dados_basicos):
    c = dados_basicos
    luna = Pets(cliente_id=c.cliente.id, nome="Luna", especie="gato")
    db.add(luna)
    db.commit()
    agendamento_de(db, c.cliente, c.pet, c)
    alvo = agendamento_de(db, c.cliente, luna, c)
    r = executar_ferramenta("cancelar_agendamento", {"inicio": "2026-11-18 09:00"}, ctx)
    assert r["ok"] is False and "de qual pet" in r["mensagem"]
    r = executar_ferramenta("cancelar_agendamento", {"inicio": "2026-11-18 09:00", "pet": "luna"}, ctx)
    assert r["acao_pendente"]["args"] == {"agendamento_id": alvo.id}


def test_executar_cancelar_de_outro_cliente_e_barrado_pelo_servico(db, ctx, dados_basicos, outro_cliente):
    """Mesmo que uma pendente adulterada chegue ate aqui, o servico confere o dono."""
    ag_b = agendamento_de(db, *outro_cliente, dados_basicos)
    texto = executar_acao({"acao": "cancelar_agendamento", "args": {"agendamento_id": ag_b.id}}, ctx)
    assert texto.startswith("Não consegui concluir")
    assert db.get(Agendamentos, ag_b.id).status == "agendado"


# ---------- cadastrar pet ----------

def test_cadastrar_pet_prepara_e_executa(db, ctx, dados_basicos):
    ctx = replace(ctx, textos_tutor="minha gata Luna, porte médio")
    r = executar_ferramenta("cadastrar_pet", {"nome": "Luna", "especie": "gato", "porte": "medio"}, ctx)
    assert r["ok"] is True
    for trecho in ("Luna", "gato", "médio", PEDIDO_SIM_NAO):
        assert trecho in r["resumo"]
    assert db.query(Pets).filter(Pets.nome == "Luna").count() == 0
    assert "Luna cadastrado" in executar_acao(r["acao_pendente"], ctx)
    luna = db.query(Pets).filter(Pets.nome == "Luna").one()
    assert (luna.cliente_id, luna.especie, luna.porte) == (dados_basicos.cliente.id, "gato", "medio")


def test_cadastrar_pet_sem_porte(ctx):
    r = executar_ferramenta("cadastrar_pet", {"nome": "Bob", "especie": "cao"},
                            replace(ctx, textos_tutor="meu cachorro Bob"))
    assert r["ok"] is True and "não informado" in r["resumo"] and "cão" in r["resumo"]


@pytest.mark.parametrize("args", [{"nome": "Bob", "especie": "papagaio"}, {"nome": "", "especie": "cao"},
                                  {"nome": "Bob", "especie": "cao", "porte": "gigante"}, {"especie": "cao"}])
def test_cadastrar_pet_invalido(ctx, args):
    assert executar_ferramenta("cadastrar_pet", args, ctx)["ok"] is False


@pytest.mark.parametrize("nome", ["Cão", "cao", "  CACHORRO ", "Gata", "outro", "Pet"])
def test_cadastrar_pet_nome_que_e_so_a_especie_vira_pergunta(ctx, nome):
    """Bug real: o tutor mandou so "Cão" e a IA usou como nome do pet."""
    r = executar_ferramenta("cadastrar_pet", {"nome": nome, "especie": "cao"}, ctx)
    assert r["ok"] is False and "NOME" in r["mensagem"] and "acao_pendente" not in r


@pytest.mark.parametrize("nome", ["Peteco", "Cãozinho", "Thor Gato", "Luna"])
def test_cadastrar_pet_nomes_normais_continuam_valendo(ctx, nome):
    r = executar_ferramenta("cadastrar_pet", {"nome": nome, "especie": "cao"}, replace(ctx, textos_tutor=f"cão {nome}"))
    assert r["ok"] is True


def test_porte_inventado_pela_ia_e_descartado(ctx):
    """Bug real: o tutor disse so "Jose" e a IA mandou porte "medio"."""
    r = executar_ferramenta("cadastrar_pet", {"nome": "Jose", "especie": "cao", "porte": "medio"},
                            replace(ctx, textos_tutor="Cão\nJose"))
    assert r["ok"] is True and "não informado" in r["resumo"]
    assert r["acao_pendente"]["args"]["porte"] is None  # nem chega a ser gravado


@pytest.mark.parametrize("porte,texto", [
    ("pequeno", "ele é pequeno"), ("pequeno", "Pequena"), ("pequeno", "porte mini"),
    ("medio", "porte medio"), ("medio", "MÉDIO"), ("medio", "ela é média"),
    ("grande", "Grande"), ("grande", "Grand"), ("grande", "porte grandão"),
])
def test_porte_que_o_tutor_escreveu_e_mantido(ctx, porte, texto):
    r = executar_ferramenta("cadastrar_pet", {"nome": "Bob", "especie": "cao", "porte": porte},
                            replace(ctx, textos_tutor=f"cachorro Bob\n{texto}"))
    assert r["acao_pendente"]["args"]["porte"] == porte


@pytest.mark.parametrize("porte,texto", [
    ("pequeno", "porte grande"), ("medio", "consulta médica"), ("grande", "ele é pequeno"),
    ("medio", "assisti uma comédia"), ("grande", "ele é agrandado"),  # a palavra tem que COMECAR no porte
])
def test_porte_diferente_do_que_o_tutor_escreveu_e_descartado(ctx, porte, texto):
    r = executar_ferramenta("cadastrar_pet", {"nome": "Bob", "especie": "cao", "porte": porte},
                            replace(ctx, textos_tutor=f"cachorro {texto}"))
    assert r["acao_pendente"]["args"]["porte"] is None


@pytest.mark.parametrize("especie", ["cao", "gato"])
def test_especie_inventada_pela_ia_vira_pergunta(ctx, especie):
    """Bug real: o tutor disse so "Pro Luiz" e a IA mandou especie "cao"."""
    r = executar_ferramenta("cadastrar_pet", {"nome": "Luiz", "especie": especie}, replace(ctx, textos_tutor="Pro Luiz"))
    assert r["ok"] is False and "ESPÉCIE" in r["mensagem"] and "acao_pendente" not in r


@pytest.mark.parametrize("especie,texto", [
    ("cao", "cachorro"), ("cao", "Cão"), ("cao", "minha cadela"), ("cao", "cãozinho"), ("cao", "Cães"),
    ("cao", "um dog"), ("gato", "gato"), ("gato", "Gata"), ("gato", "gatinho"), ("gato", "Luiz gato medio"),
    ("gato", "felino"),
])
def test_especie_que_o_tutor_escreveu_e_aceita(ctx, especie, texto):
    r = executar_ferramenta("cadastrar_pet", {"nome": "Luiz", "especie": especie}, replace(ctx, textos_tutor=texto))
    assert r["ok"] is True


@pytest.mark.parametrize("especie,texto", [
    ("gato", "meu cachorro Luiz"), ("cao", "minha gata Luiz"),  # disse outra especie
    ("gato", "bagatela"), ("cao", "vocação"),  # a palavra tem que COMECAR na especie
])
def test_especie_diferente_da_que_o_tutor_escreveu_e_barrada(ctx, especie, texto):
    r = executar_ferramenta("cadastrar_pet", {"nome": "Luiz", "especie": especie}, replace(ctx, textos_tutor=texto))
    assert r["ok"] is False and "ESPÉCIE" in r["mensagem"]


def test_especie_outro_nao_e_conferida(ctx):
    assert executar_ferramenta("cadastrar_pet", {"nome": "Jose", "especie": "outro"},
                               replace(ctx, textos_tutor="Jose coelho"))["ok"] is True


# ---------- horario pedido x horario escolhido ----------

def _agendar(ctx, textos, inicio=TERCA_10):
    return executar_ferramenta("agendar", {"servico": "consulta", "pet": "Rex", "inicio": inicio},
                               replace(ctx, textos_tutor=textos))


@pytest.mark.parametrize("texto", ["terça 10h", "10hs", "10:00", "10 horas", "10h30", "às 10:30", "10H",
                                   "10h ou 11h", "quero 11h ou 10h", "dia 17, 10hrs"])
def test_horario_que_o_tutor_pediu_e_aceito(ctx, texto):
    assert _agendar(ctx, texto)["ok"] is True


@pytest.mark.parametrize("texto", ["banho para o thor amanhã 13hs", "13h", "13H", "11:30", "9hs ou 11hs"])
def test_horario_diferente_do_pedido_nao_prepara(ctx, texto):
    """Bug real: o tutor pediu 13h (almoco), a IA escolheu 14:00 e nao avisou."""
    r = _agendar(ctx, texto)
    assert r["ok"] is False and "pediu" in r["mensagem"] and "10:00" in r["mensagem"]
    assert "acao_pendente" not in r


def test_o_caso_da_foto_13h_nao_vira_14h(ctx):
    r = _agendar(ctx, "banho para o thor amanhã 13hs", inicio="2026-11-17 14:00")
    assert r["ok"] is False and "13h" in r["mensagem"] and "14:00" in r["mensagem"]


@pytest.mark.parametrize("texto", ["10", "a primeira", "às duas da tarde", "dia 17", "terça", "pode ser", "",
                                   "tem 3 horários livres?",  # o "h" de "horários" nao e uma hora
                                   "113h"])  # numero maior nao vira "13h"
def test_sem_hora_escrita_com_marca_nao_ha_o_que_conferir(ctx, texto):
    assert _agendar(ctx, texto)["ok"] is True


def test_so_a_ultima_mensagem_do_tutor_conta(ctx):
    assert _agendar(ctx, "quero às 11h\n10")["ok"] is True  # 11h nao estava livre; ele escolheu 10
    assert _agendar(ctx, "quero às 10h\n11h")["ok"] is False  # agora ele pediu 11h


def test_horario_fora_do_expediente_continua_com_a_mensagem_de_antes(ctx):
    r = _agendar(ctx, "13h", inicio="2026-11-17 13:00")
    assert r["ok"] is False and "nao esta livre" in r["mensagem"]


# ---------- pendente invalida ----------

@pytest.mark.parametrize("pendente", [{}, {"acao": "apagar"}, {"acao": "agendar", "args": {"x": 1}},
                                      {"acao": "agendar"}, {"acao": "cancelar_agendamento", "args": {}}])
def test_pendente_invalida_nao_grava(db, ctx, pendente):
    assert "Não consegui concluir" in executar_acao(pendente, ctx)
    assert db.query(Agendamentos).count() == 0


# ---------- informacoes_clinica (leitura do arquivo app/dados/clinica.md) ----------

def test_informacoes_clinica_traz_o_texto_e_o_aviso(ctx):
    r = executar_ferramenta("informacoes_clinica", {}, ctx)
    assert r["ok"] is True
    assert "Avenida Duque de Caxias, 925" in r["informacoes"]
    assert "nao tem essa informacao" in r["mensagem"]


def test_informacoes_clinica_recusa_argumento(ctx):
    r = executar_ferramenta("informacoes_clinica", {"cliente_id": 99}, ctx)
    assert r["ok"] is False and "informacoes" not in r


def test_informacoes_clinica_sem_arquivo_vira_ok_false(ctx, monkeypatch):
    from app.erros import InformacoesClinicaIndisponiveis
    from app.servicos import clinica

    def falha():
        raise InformacoesClinicaIndisponiveis()
    monkeypatch.setattr(clinica, "ler_informacoes_clinica", falha)
    r = executar_ferramenta("informacoes_clinica", {}, ctx)
    assert r == {"ok": False, "mensagem": "As informacoes da clinica nao estao disponiveis agora."}


# ---------- pet duplicado ----------

def test_cadastrar_pet_que_o_tutor_ja_tem_nao_pede_confirmacao(ctx):
    """Bug real: depois do "sim" a IA propos cadastrar o Zeca de novo e o tutor ficou com dois."""
    r = executar_ferramenta("cadastrar_pet", {"nome": "Rex", "especie": "cao"},
                            replace(ctx, textos_tutor="meu cachorro Rex"))
    assert r["ok"] is False and "acao_pendente" not in r
    assert "JÁ tem o pet Rex" in r["mensagem"]
    assert "na lista de pets" in r["mensagem"] and "sem a palavra" in r["mensagem"]  # a trava barra "cadastrado!"


@pytest.mark.parametrize("nome", ["rex", "REX", " Rex ", "Réx"])
def test_cadastrar_pet_duplicado_ignora_maiusculas_acentos_e_espacos(ctx, nome):
    r = executar_ferramenta("cadastrar_pet", {"nome": nome, "especie": "cao"},
                            replace(ctx, textos_tutor="meu cachorro"))
    assert r["ok"] is False and "JÁ tem" in r["mensagem"]


def test_cadastrar_pet_com_nome_de_pet_de_outro_tutor_vale(ctx, outro_cliente):
    """Mimi e da Bruno; a Maria (ctx) pode ter uma Mimi dela."""
    r = executar_ferramenta("cadastrar_pet", {"nome": "Mimi", "especie": "gato"},
                            replace(ctx, textos_tutor="minha gata Mimi"))
    assert r["ok"] is True and "acao_pendente" in r


def test_cadastrar_pet_com_nome_de_pet_inativo_vale(db, ctx, dados_basicos):
    dados_basicos.pet.ativo = 0
    db.commit()
    r = executar_ferramenta("cadastrar_pet", {"nome": "Rex", "especie": "cao"},
                            replace(ctx, textos_tutor="meu cachorro Rex"))
    assert r["ok"] is True


def test_confirmar_cadastro_repetido_nao_duplica_e_segue_o_fluxo(db, ctx, dados_basicos):
    """Se o pet apareceu entre a pergunta e o "sim" (painel, duas confirmacoes), nao grava de novo."""
    from app.ia.ferramentas import PERGUNTA_APOS_PET
    pendente = {"acao": "cadastrar_pet", "args": {"nome": "Rex", "especie": "cao", "porte": None}}
    assert executar_acao(pendente, ctx) == f"Rex já está cadastrado(a)! 🐾 {PERGUNTA_APOS_PET}"
    assert db.query(Pets).filter(Pets.cliente_id == dados_basicos.cliente.id, Pets.nome == "Rex").count() == 1
