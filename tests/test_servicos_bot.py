"""
Testes das funcoes de servico novas usadas pelo bot (Etapa 5):
conversas, configuracoes, buscar_cliente_por_telefone, ultimas_mensagens e
listar_proximos_do_cliente.
"""

from datetime import datetime

from app.models import Conversas
from app.servicos.agenda import cancelar_agendamento, criar_agendamento, listar_proximos_do_cliente
from app.servicos.clientes import buscar_cliente_por_telefone
from app.servicos.configuracoes import obter_configuracao
from app.servicos.conversas import ler_dados, obter_ou_criar_conversa, salvar_conversa
from app.servicos.mensagens import registrar_entrada, registrar_saida, ultimas_mensagens

AGORA = datetime(2026, 11, 16, 8, 0)
TEL = "5511900000001"


def test_obter_ou_criar_conversa_cria_uma_vez(db):
    c1 = obter_ou_criar_conversa(db, TEL, AGORA)
    c2 = obter_ou_criar_conversa(db, TEL, AGORA)
    assert c1.id == c2.id and c1.etapa == "inicio" and ler_dados(c1) == {}
    assert db.query(Conversas).count() == 1


def test_salvar_conversa(db, dados_basicos):
    c = obter_ou_criar_conversa(db, TEL, AGORA)
    salvar_conversa(db, c, "confirmar", {"pendente": {"acao": "agendar"}, "nome": "Ação"},
                    datetime(2026, 11, 16, 9, 30), cliente_id=dados_basicos.cliente.id)
    db.expire_all()
    c = db.query(Conversas).one()
    assert (c.etapa, c.cliente_id, c.atualizado_em) == ("confirmar", dados_basicos.cliente.id, "2026-11-16 09:30")
    assert ler_dados(c) == {"pendente": {"acao": "agendar"}, "nome": "Ação"}


def test_salvar_conversa_sem_cliente_mantem_o_atual(db, dados_basicos):
    c = obter_ou_criar_conversa(db, TEL, AGORA)
    salvar_conversa(db, c, "livre", {}, AGORA, cliente_id=dados_basicos.cliente.id)
    salvar_conversa(db, c, "confirmar", {}, AGORA)
    assert c.cliente_id == dados_basicos.cliente.id


def test_obter_configuracao(db):
    assert obter_configuracao(db, "nome_estabelecimento", "padrao") == "VetFlow"
    assert obter_configuracao(db, "nao_existe", "padrao") == "padrao"


def test_buscar_cliente_por_telefone(db, dados_basicos):
    assert buscar_cliente_por_telefone(db, dados_basicos.cliente.telefone).id == dados_basicos.cliente.id
    assert buscar_cliente_por_telefone(db, "5511000000000") is None


def test_ultimas_mensagens_ordem_limite_e_sem_midia(db):
    for i in range(6):
        registrar_entrada(db, f"E{i}", TEL, f"oi {i}", AGORA)
        registrar_saida(db, TEL, f"resp {i}", AGORA)
    registrar_entrada(db, "MIDIA", TEL, None, AGORA)
    registrar_entrada(db, "OUTRO", "5511900000002", "de outro", AGORA)
    r = ultimas_mensagens(db, TEL, limite=4)
    assert r == [("entrada", "oi 4"), ("saida", "resp 4"), ("entrada", "oi 5"), ("saida", "resp 5")]


def test_listar_proximos_do_cliente(db, dados_basicos):
    c = dados_basicos
    tarde = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 15, 0), AGORA)
    cedo = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 9, 0), AGORA)
    cancelado = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 10, 0), AGORA)
    cancelar_agendamento(db, cancelado.id)
    ids = [a.id for a in listar_proximos_do_cliente(db, c.cliente.id, AGORA)]
    assert ids == [cedo.id, tarde.id]
    # depois que o horario passou, sai da lista
    depois = datetime(2026, 11, 17, 9, 1)
    assert [a.id for a in listar_proximos_do_cliente(db, c.cliente.id, depois)] == [tarde.id]
    assert [a.id for a in listar_proximos_do_cliente(db, c.cliente.id, AGORA, limite=1)] == [cedo.id]


def test_listar_proximos_inclui_confirmado_e_exclui_outro_cliente(db, dados_basicos):
    from app.servicos.agenda import atualizar_status_agendamento
    c = dados_basicos
    ag = criar_agendamento(db, c.cliente.id, c.pet.id, c.servico_consulta.id, datetime(2026, 11, 17, 9, 0), AGORA)
    atualizar_status_agendamento(db, ag.id, "confirmado")
    assert [a.status for a in listar_proximos_do_cliente(db, c.cliente.id, AGORA)] == ["confirmado"]
    assert listar_proximos_do_cliente(db, c.cliente.id + 1000, AGORA) == []


# ---------- transbordo (etapa "humano") ----------

from datetime import timedelta

from app.servicos.conversas import em_atendimento_humano, iniciar_atendimento_humano


def test_iniciar_atendimento_humano_limpa_dados_e_marca_hora(db, dados_basicos):
    c = obter_ou_criar_conversa(db, TEL, AGORA)
    salvar_conversa(db, c, "confirmar", {"pendente": {"acao": "agendar"}}, AGORA)
    depois = datetime(2026, 11, 16, 9, 30)
    iniciar_atendimento_humano(db, c, depois, dados_basicos.cliente.id)
    db.refresh(c)
    assert (c.etapa, ler_dados(c), c.cliente_id, c.atualizado_em) == (
        "humano", {}, dados_basicos.cliente.id, "2026-11-16 09:30")


def test_em_atendimento_humano_vale_por_24h(db, dados_basicos):
    c = obter_ou_criar_conversa(db, TEL, AGORA)
    iniciar_atendimento_humano(db, c, AGORA, dados_basicos.cliente.id)
    assert em_atendimento_humano(c, AGORA)
    assert em_atendimento_humano(c, AGORA + timedelta(hours=23, minutes=59))
    assert not em_atendimento_humano(c, AGORA + timedelta(hours=24))


def test_outra_etapa_nao_e_atendimento_humano(db):
    c = obter_ou_criar_conversa(db, TEL, AGORA)
    for nome_etapa in ("inicio", "livre", "confirmar"):
        salvar_conversa(db, c, nome_etapa, {}, AGORA)
        assert not em_atendimento_humano(c, AGORA)
