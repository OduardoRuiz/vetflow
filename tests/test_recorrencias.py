"""
Testes de servicos/recorrencias.py e whatsapp/lembretes.py (a rotina das 12h),
com envio FALSO de WhatsApp. Agora = segunda 16/11/2026 12:00.
"""

from datetime import date, datetime

import pytest

from app.erros import EnderecoObrigatorio, PetNaoEncontrado, ProdutoNaoEncontrado, RecorrenciaNaoEncontrada
from app.models import Conversas, MensagensLog, Pedidos, Produtos
from app.servicos import recorrencias
from app.servicos.conversas import ler_dados, obter_ou_criar_conversa, salvar_conversa
from app.whatsapp import cliente_evolution, lembretes

AGORA = datetime(2026, 11, 16, 12, 0)


def nova(db, loja, intervalo=30, entrega="retirada", endereco_id=None, primeira=None, produto=None, pet_id=None):
    return recorrencias.criar_recorrencia(db, loja.cliente.id, (produto or loja.racao).id, 1, intervalo, entrega,
                                          endereco_id, AGORA, pet_id=pet_id, primeira_data=primeira)


@pytest.fixture
def enviados(monkeypatch):
    lista = []
    monkeypatch.setattr(cliente_evolution, "enviar_texto", lambda tel, txt: lista.append((tel, txt)))
    return lista


# ---------- servico ----------

def test_criar_recorrencia_proxima_data_padrao(db, loja):
    r = nova(db, loja, intervalo=30)
    assert (r.proxima_data, r.ativa, r.produto_nome, r.cliente_nome) == ("2026-12-16", True,
                                                                          "Golden Fórmula Adultos", "Maria Silva")


def test_criar_recorrencia_com_primeira_data_e_pet(db, loja):
    r = nova(db, loja, primeira=date(2026, 11, 16), pet_id=loja.pet.id)
    assert (r.proxima_data, r.pet_nome) == ("2026-11-16", "Rex")


def test_criar_recorrencia_validacoes(db, loja):
    with pytest.raises(EnderecoObrigatorio):
        nova(db, loja, entrega="entrega")
    assert nova(db, loja, entrega="entrega", endereco_id=loja.endereco.id).endereco_id == loja.endereco.id
    loja.racao.ativo = 0
    db.commit()
    with pytest.raises(ProdutoNaoEncontrado):
        nova(db, loja)
    with pytest.raises(PetNaoEncontrado):
        nova(db, loja, produto=loja.areia, pet_id=9999)


def test_listar_pausar_reativar(db, loja):
    r = nova(db, loja)
    recorrencias.definir_ativa(db, r.id, False)
    assert recorrencias.listar_recorrencias(db) == []
    assert len(recorrencias.listar_recorrencias(db, so_ativas=False)) == 1
    recorrencias.definir_ativa(db, r.id, True)
    assert [x.id for x in recorrencias.listar_recorrencias(db, cliente_id=loja.cliente.id)] == [r.id]


def test_outro_cliente_nao_mexe(db, loja):
    r = nova(db, loja)
    with pytest.raises(RecorrenciaNaoEncontrada):
        recorrencias.definir_ativa(db, r.id, False, cliente_id=loja.cliente.id + 50)


def test_vencidas_so_ativas_ate_hoje_de_quem_aceita_lembretes(db, loja):
    hoje = nova(db, loja, primeira=date(2026, 11, 16))
    atrasada = nova(db, loja, primeira=date(2026, 11, 10), produto=loja.areia)
    nova(db, loja, primeira=date(2026, 11, 17))                       # amanha: fora
    pausada = nova(db, loja, primeira=date(2026, 11, 16))
    recorrencias.definir_ativa(db, pausada.id, False)
    assert [r.id for r in recorrencias.listar_vencidas(db, AGORA)] == [atrasada.id, hoje.id]

    loja.cliente.aceita_lembretes = 0
    db.commit()
    assert recorrencias.listar_vencidas(db, AGORA) == []


def test_vencidas_ignoram_produto_inativo_e_cliente_inativo(db, loja):
    nova(db, loja, primeira=date(2026, 11, 16))
    loja.racao.ativo = 0
    db.commit()
    assert recorrencias.listar_vencidas(db, AGORA) == []
    loja.racao.ativo = 1
    loja.cliente.ativo = 0
    db.commit()
    assert recorrencias.listar_vencidas(db, AGORA) == []


# ---------- previsao de lembretes (so leitura) ----------

def ids_previstos(db, dia):
    return [r.id for r in recorrencias.lembretes_previstos(db, dia, AGORA)]


def test_previsao_dia_exato_e_repeticoes_pelo_intervalo(db, loja):
    r = nova(db, loja, intervalo=7, primeira=date(2026, 11, 20))
    assert ids_previstos(db, date(2026, 11, 19)) == []           # antes do 1o lembrete
    assert ids_previstos(db, date(2026, 11, 20)) == [r.id]       # o 1o
    assert ids_previstos(db, date(2026, 11, 21)) == []           # entre dois lembretes
    assert ids_previstos(db, date(2026, 11, 27)) == [r.id]       # +7
    assert ids_previstos(db, date(2026, 12, 4)) == [r.id]        # +14


def test_previsao_de_atrasada_conta_o_intervalo_a_partir_de_hoje(db, loja):
    """Vencida em 10/11 sai HOJE (16/11); o proximo e hoje + intervalo, nao 20/11."""
    r = nova(db, loja, intervalo=10, primeira=date(2026, 11, 10))
    assert ids_previstos(db, date(2026, 11, 16)) == [r.id]
    assert ids_previstos(db, date(2026, 11, 20)) == []
    assert ids_previstos(db, date(2026, 11, 26)) == [r.id]


def test_previsao_de_hoje_e_igual_as_vencidas(db, loja):
    nova(db, loja, primeira=date(2026, 11, 16))
    nova(db, loja, primeira=date(2026, 11, 10), produto=loja.areia)
    nova(db, loja, primeira=date(2026, 11, 17))
    assert ids_previstos(db, date(2026, 11, 16)) == [r.id for r in recorrencias.listar_vencidas(db, AGORA)]
    assert len(ids_previstos(db, date(2026, 11, 16))) == 2


def test_previsao_de_data_passada_e_vazia(db, loja):
    nova(db, loja, intervalo=1, primeira=date(2026, 11, 10))
    assert ids_previstos(db, date(2026, 11, 15)) == []


def test_previsao_intervalo_de_um_dia_sai_todo_dia(db, loja):
    r = nova(db, loja, intervalo=1, primeira=date(2026, 11, 17))
    assert [ids_previstos(db, date(2026, 11, d)) for d in (16, 17, 18, 30)] == [[], [r.id], [r.id], [r.id]]


def test_previsao_ignora_pausada_cliente_que_pediu_parar_e_produto_inativo(db, loja):
    pausada = nova(db, loja, primeira=date(2026, 12, 15))
    recorrencias.definir_ativa(db, pausada.id, False)
    assert ids_previstos(db, date(2026, 12, 15)) == []
    recorrencias.definir_ativa(db, pausada.id, True)
    assert ids_previstos(db, date(2026, 12, 15)) == [pausada.id]

    loja.cliente.aceita_lembretes = 0
    db.commit()
    assert ids_previstos(db, date(2026, 12, 15)) == []
    loja.cliente.aceita_lembretes = 1
    loja.racao.ativo = 0
    db.commit()
    assert ids_previstos(db, date(2026, 12, 15)) == []
    loja.racao.ativo = 1
    loja.cliente.ativo = 0
    db.commit()
    assert ids_previstos(db, date(2026, 12, 15)) == []


def test_previsao_so_le_nao_avanca_nem_grava(db, loja):
    r = nova(db, loja, intervalo=7, primeira=date(2026, 11, 20))
    ids_previstos(db, date(2026, 11, 27))
    assert recorrencias.listar_recorrencias(db)[0].proxima_data == "2026-11-20"
    assert recorrencias.listar_recorrencias(db)[0].id == r.id


def test_avancar_e_antecipar(db, loja):
    r = nova(db, loja, intervalo=30, primeira=date(2026, 11, 1))
    assert recorrencias.avancar_recorrencia(db, r.id, AGORA).proxima_data == "2026-12-16"
    assert recorrencias.antecipar_para_hoje(db, r.id, AGORA).proxima_data == "2026-11-16"


def test_pedido_da_recorrencia(db, loja):
    r = nova(db, loja, entrega="entrega", endereco_id=loja.endereco.id)
    p = recorrencias.pedido_da_recorrencia(db, r.id, loja.cliente.id, AGORA)
    assert (p.origem, p.recorrencia_id, p.entrega_tipo, p.total_centavos) == ("recorrencia", r.id, "entrega", 18990)


def test_pedido_de_recorrencia_inativa_ou_de_outro(db, loja):
    r = nova(db, loja)
    with pytest.raises(RecorrenciaNaoEncontrada):
        recorrencias.pedido_da_recorrencia(db, r.id, loja.cliente.id + 9, AGORA)
    recorrencias.definir_ativa(db, r.id, False)
    with pytest.raises(RecorrenciaNaoEncontrada):
        recorrencias.pedido_da_recorrencia(db, r.id, loja.cliente.id, AGORA)


# ---------- rotina de lembretes ----------

def test_lembrete_envia_deixa_pendente_avanca_e_registra(db, loja, enviados):
    r = nova(db, loja, intervalo=30, primeira=date(2026, 11, 16), pet_id=loja.pet.id)
    res = lembretes.rodar_lembretes(db, AGORA)
    assert (res.enviados, res.pulados, res.falhas) == (1, 0, 0)
    ((tel, texto),) = enviados
    assert tel == loja.cliente.telefone
    for trecho in ("Oi, Maria!", "do Rex", "1x Golden Fórmula Adultos (15 kg)", "R$ 189,90", "retirada na loja",
                   "Responda somente *sim* ou *não*", "*parar*"):
        assert trecho in texto
    conversa = db.query(Conversas).filter(Conversas.telefone == tel).one()
    assert conversa.etapa == "confirmar"
    assert ler_dados(conversa)["pendente"] == {"acao": "pedido_recorrencia", "args": {"recorrencia_id": r.id}}
    assert recorrencias.obter_recorrencia_detalhe(db, r.id).proxima_data == "2026-12-16"
    assert db.query(MensagensLog).filter(MensagensLog.direcao == "saida").count() == 1
    assert db.query(Pedidos).count() == 0   # pedido so depois do "sim"


def test_rodar_duas_vezes_no_mesmo_dia_nao_repete(db, loja, enviados):
    nova(db, loja, primeira=date(2026, 11, 16))
    lembretes.rodar_lembretes(db, AGORA)
    salvar_conversa(db, db.query(Conversas).one(), "livre", {}, AGORA)
    assert lembretes.rodar_lembretes(db, AGORA).enviados == 0
    assert len(enviados) == 1


def test_conversa_ocupada_e_pulada_sem_avancar(db, loja, enviados):
    r = nova(db, loja, primeira=date(2026, 11, 16))
    conversa = obter_ou_criar_conversa(db, loja.cliente.telefone, AGORA)
    salvar_conversa(db, conversa, "confirmar", {"pendente": {"acao": "agendar"}}, AGORA)
    res = lembretes.rodar_lembretes(db, AGORA)
    assert (res.enviados, res.pulados) == (0, 1) and enviados == []
    assert recorrencias.obter_recorrencia_detalhe(db, r.id).proxima_data == "2026-11-16"  # tenta amanha


def test_falha_no_whatsapp_nao_avanca(db, loja, monkeypatch):
    r = nova(db, loja, primeira=date(2026, 11, 16))

    def falhar(tel, txt):
        raise cliente_evolution.ErroEnvioWhatsApp("HTTP 500")

    monkeypatch.setattr(cliente_evolution, "enviar_texto", falhar)
    assert lembretes.rodar_lembretes(db, AGORA).falhas == 1
    assert recorrencias.obter_recorrencia_detalhe(db, r.id).proxima_data == "2026-11-16"
    assert db.query(Conversas).one().etapa == "inicio"


def test_quem_pediu_parar_nao_recebe(db, loja, enviados):
    nova(db, loja, primeira=date(2026, 11, 16))
    loja.cliente.aceita_lembretes = 0
    db.commit()
    assert lembretes.rodar_lembretes(db, AGORA).enviados == 0 and enviados == []


def test_lembrete_de_entrega(db, loja, enviados):
    nova(db, loja, entrega="entrega", endereco_id=loja.endereco.id, primeira=date(2026, 11, 16))
    lembretes.rodar_lembretes(db, AGORA)
    assert "entrega no seu endereço" in enviados[0][1]
    assert "Rua das Flores" not in enviados[0][1]   # endereco completo nao vai na mensagem automatica


def test_rotina_do_agendador_usa_sessao_propria_e_relogio_unico(engine, db, loja, monkeypatch, enviados):
    from sqlalchemy.orm import sessionmaker

    from app import agendador, relogio
    nova(db, loja, primeira=date(2026, 11, 16))
    monkeypatch.setattr(agendador, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(relogio, "agora_local", lambda: AGORA)
    agendador.tarefa_recompra()
    assert len(enviados) == 1


def test_agendador_tem_a_tarefa_diaria_na_hora_configurada(monkeypatch):
    from app import agendador
    monkeypatch.setattr(agendador.config, "agendador_hora", 12)
    job = agendador.criar_agendador().get_job("recompra_diaria")
    assert str(job.trigger) == "cron[hour='12', minute='0']"
    assert job.max_instances == 1


def test_conversa_com_atendente_e_pulada(db, loja, enviados):
    r = nova(db, loja, primeira=date(2026, 11, 16))
    conversa = obter_ou_criar_conversa(db, loja.cliente.telefone, AGORA)
    salvar_conversa(db, conversa, "humano", {}, AGORA)
    res = lembretes.rodar_lembretes(db, AGORA)
    assert (res.enviados, res.pulados) == (0, 1) and enviados == []
    assert recorrencias.obter_recorrencia_detalhe(db, r.id).proxima_data == "2026-11-16"


def test_atendimento_vencido_nao_trava_os_lembretes(db, loja, enviados):
    """Passou o prazo do atendente e o tutor nao escreveu mais: o lembrete volta a sair."""
    nova(db, loja, primeira=date(2026, 11, 16))
    conversa = obter_ou_criar_conversa(db, loja.cliente.telefone, AGORA)
    salvar_conversa(db, conversa, "humano", {}, datetime(2026, 11, 15, 12, 0))  # 24h antes de AGORA
    assert lembretes.rodar_lembretes(db, AGORA).enviados == 1
    assert db.query(Conversas).one().etapa == "confirmar"
