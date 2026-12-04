"""
Testes de servicos/produtos.py, servicos/pedidos.py e servicos/relatorios.py
(banco em memoria do conftest, fixture `loja`).
"""

from datetime import date, datetime

import pytest

from app.erros import (
    ClienteNaoEncontrado,
    EnderecoNaoEncontrado,
    EnderecoObrigatorio,
    EstoqueInsuficiente,
    PedidoInvalido,
    PedidoJaCancelado,
    PedidoNaoCancelavel,
    PedidoNaoEncontrado,
    ProdutoNaoEncontrado,
    TransicaoInvalida,
)
from app.models import Agendamentos, Clientes, Enderecos, ItensPedido, Pedidos, Produtos
from app.schemas import ItemPedidoEntrada, ProdutoAtualizacao, ProdutoEntrada
from app.servicos import pedidos, produtos, relatorios

AGORA = datetime(2026, 11, 16, 10, 0)


def item(produto, quantidade=1):
    return ItemPedidoEntrada(produto_id=produto.id, quantidade=quantidade)


def novo_pedido(db, loja, itens=None, entrega="retirada", endereco_id=None, agora=AGORA):
    return pedidos.criar_pedido(db, loja.cliente.id, itens or [item(loja.racao)], entrega, endereco_id,
                                "painel", agora)


def estoque(db, produto):
    db.expire_all()
    return db.get(Produtos, produto.id).estoque


# ---------- produtos ----------

def test_criar_listar_atualizar_desativar_produto(db):
    p = produtos.criar_produto(db, ProdutoEntrada(nome="Whiskas Sachê", categoria="racao", unidade="85 g",
                                                  preco_centavos=350, estoque=40))
    assert [x.nome for x in produtos.listar_produtos(db)] == ["Whiskas Sachê"]
    produtos.atualizar_produto(db, p.id, ProdutoAtualizacao(estoque=35, preco_centavos=399))
    assert (p.estoque, p.preco_centavos) == (35, 399)
    produtos.desativar_produto(db, p.id)
    assert produtos.listar_produtos(db) == []
    assert len(produtos.listar_produtos(db, incluir_inativos=True)) == 1
    produtos.reativar_produto(db, p.id)
    assert len(produtos.listar_produtos(db)) == 1


def test_listar_produtos_por_categoria(db, loja):
    assert [p.nome for p in produtos.listar_produtos(db, categoria="areia")] == ["Areia Pipicat Classic"]


def test_produto_inexistente(db):
    with pytest.raises(ProdutoNaoEncontrado):
        produtos.obter_produto(db, 999)


def test_produto_atualizacao_nao_aceita_null():
    with pytest.raises(ValueError):
        ProdutoAtualizacao(estoque=None)


def test_buscar_produto_por_nome(db, loja):
    assert produtos.buscar_produto_por_nome(db, "golden").id == loja.racao.id
    assert produtos.buscar_produto_por_nome(db, "pipicat").id == loja.areia.id
    with pytest.raises(ProdutoNaoEncontrado):
        produtos.buscar_produto_por_nome(db, "royal canin")
    # bug real: a IA copia o nome da lista, com a unidade
    assert produtos.buscar_produto_por_nome(db, "Areia Pipicat Classic (4 kg)").id == loja.areia.id
    assert produtos.buscar_produto_por_nome(db, "areia pipicat classic (4 KG)").id == loja.areia.id
    with pytest.raises(ProdutoNaoEncontrado):
        produtos.buscar_produto_por_nome(db, "Areia Pipicat Classic (10 kg)")   # unidade errada
    produtos.desativar_produto(db, loja.racao.id)       # produto fora de linha: o bot nao vende
    with pytest.raises(ProdutoNaoEncontrado):
        produtos.buscar_produto_por_nome(db, "golden")



def test_buscar_produto_nome_igual_vence_a_unidade(db):
    """O nome sem unidade continua tendo prioridade: "Racao Gato" nao fica ambiguo com "Racao Gato Filhote"."""
    gato = produtos.criar_produto(db, ProdutoEntrada(nome="Racao Gato", categoria="racao", unidade="1 kg",
                                                     preco_centavos=1000, estoque=5))
    produtos.criar_produto(db, ProdutoEntrada(nome="Racao Gato Filhote", categoria="racao", unidade="1 kg",
                                              preco_centavos=1000, estoque=5))
    assert produtos.buscar_produto_por_nome(db, "racao gato").id == gato.id
    assert produtos.buscar_produto_por_nome(db, "Racao Gato (1 kg)").id == gato.id


def test_nome_com_unidade(db):
    sem = produtos.criar_produto(db, ProdutoEntrada(nome="Coleira", categoria="outro", preco_centavos=1000, estoque=1))
    assert produtos.nome_com_unidade(sem) == "Coleira"
    com = produtos.criar_produto(db, ProdutoEntrada(nome="Areia X", categoria="areia", unidade="4 kg",
                                                    preco_centavos=1000, estoque=1))
    assert produtos.nome_com_unidade(com) == "Areia X (4 kg)"


# ---------- criar pedido ----------

def test_criar_pedido_retirada_grava_itens_preco_total_e_baixa_estoque(db, loja):
    p = novo_pedido(db, loja, [item(loja.racao, 2), item(loja.areia, 1)])
    assert (p.status, p.origem, p.entrega_tipo, p.endereco) == ("pendente", "painel", "retirada", None)
    assert p.total_centavos == 2 * 18990 + 2490
    assert [(i.produto_nome, i.quantidade, i.preco_unit_centavos) for i in p.itens] == [
        ("Golden Fórmula Adultos", 2, 18990), ("Areia Pipicat Classic", 1, 2490)]
    assert (estoque(db, loja.racao), estoque(db, loja.areia)) == (8, 1)
    assert p.criado_em == "2026-11-16 10:00"


def test_preco_do_item_e_o_do_momento_da_compra(db, loja):
    p = novo_pedido(db, loja)
    produtos.atualizar_produto(db, loja.racao.id, ProdutoAtualizacao(preco_centavos=25000))
    assert pedidos.obter_pedido_detalhe(db, p.id).itens[0].preco_unit_centavos == 18990


def test_criar_pedido_entrega_com_endereco(db, loja):
    p = novo_pedido(db, loja, entrega="entrega", endereco_id=loja.endereco.id)
    assert p.endereco == "Rua das Flores, 123 - Centro, Sao Paulo/SP"


def test_entrega_sem_endereco(db, loja):
    with pytest.raises(EnderecoObrigatorio):
        novo_pedido(db, loja, entrega="entrega")
    assert db.query(Pedidos).count() == 0


def test_entrega_com_endereco_de_outro_cliente(db, loja):
    outro = Clientes(nome="Bruno", telefone="5511900000002")
    db.add(outro)
    db.flush()
    end_b = Enderecos(cliente_id=outro.id, rua="R", numero="1", cidade="X", uf="SP", padrao=1)
    db.add(end_b)
    db.commit()
    with pytest.raises(EnderecoNaoEncontrado):
        novo_pedido(db, loja, entrega="entrega", endereco_id=end_b.id)


def test_retirada_ignora_endereco_enviado(db, loja):
    assert novo_pedido(db, loja, entrega="retirada", endereco_id=loja.endereco.id).endereco is None


def test_estoque_insuficiente_nao_grava_nada(db, loja):
    with pytest.raises(EstoqueInsuficiente, match="Areia Pipicat"):
        novo_pedido(db, loja, [item(loja.racao, 1), item(loja.areia, 3)])
    assert db.query(Pedidos).count() == 0 and db.query(ItensPedido).count() == 0
    assert (estoque(db, loja.racao), estoque(db, loja.areia)) == (10, 2)  # rollback devolveu a racao


def test_estoque_exato_pode_zerar(db, loja):
    novo_pedido(db, loja, [item(loja.areia, 2)])
    assert estoque(db, loja.areia) == 0
    with pytest.raises(EstoqueInsuficiente):
        novo_pedido(db, loja, [item(loja.areia, 1)])


def test_produto_sem_estoque(db, loja):
    with pytest.raises(EstoqueInsuficiente):
        novo_pedido(db, loja, [item(loja.xampu, 1)])


def test_produto_inativo_ou_inexistente(db, loja):
    produtos.desativar_produto(db, loja.racao.id)
    with pytest.raises(ProdutoNaoEncontrado):
        novo_pedido(db, loja)
    with pytest.raises(ProdutoNaoEncontrado):
        pedidos.criar_pedido(db, loja.cliente.id, [ItemPedidoEntrada(produto_id=999, quantidade=1)],
                             "retirada", None, "painel", AGORA)
    assert db.query(Pedidos).count() == 0


def test_pedido_sem_itens_ou_com_produto_repetido(db, loja):
    with pytest.raises(PedidoInvalido):
        pedidos.criar_pedido(db, loja.cliente.id, [], "retirada", None, "painel", AGORA)
    with pytest.raises(PedidoInvalido):
        novo_pedido(db, loja, [item(loja.racao), item(loja.racao)])


def test_cliente_inativo_nao_pede(db, loja):
    loja.cliente.ativo = 0
    db.commit()
    with pytest.raises(ClienteNaoEncontrado):
        novo_pedido(db, loja)


def test_garantia_final_do_banco_vira_estoque_insuficiente_com_rollback(db, loja, monkeypatch):
    """Se o banco barrar no commit (CHECK estoque >= 0), nada fica gravado."""
    from sqlalchemy.exc import IntegrityError
    commit_original = db.commit

    def commit_que_falha():
        monkeypatch.setattr(db, "commit", commit_original)
        raise IntegrityError("UPDATE produtos", {}, Exception("CHECK constraint failed"))

    monkeypatch.setattr(db, "commit", commit_que_falha)
    with pytest.raises(EstoqueInsuficiente):
        novo_pedido(db, loja, [item(loja.racao, 1)])
    assert db.query(Pedidos).count() == 0
    assert estoque(db, loja.racao) == 10


# ---------- cancelar e status ----------

def test_cancelar_devolve_o_estoque(db, loja):
    p = novo_pedido(db, loja, [item(loja.racao, 3)])
    assert estoque(db, loja.racao) == 7
    c = pedidos.cancelar_pedido(db, p.id, datetime(2026, 11, 16, 11, 0))
    assert (c.status, c.atualizado_em) == ("cancelado", "2026-11-16 11:00")
    assert estoque(db, loja.racao) == 10


def test_cancelar_duas_vezes_nao_devolve_em_dobro(db, loja):
    p = novo_pedido(db, loja, [item(loja.racao, 3)])
    pedidos.cancelar_pedido(db, p.id, AGORA)
    with pytest.raises(PedidoJaCancelado):
        pedidos.cancelar_pedido(db, p.id, AGORA)
    assert estoque(db, loja.racao) == 10


def test_pedido_entregue_nao_cancela(db, loja):
    p = novo_pedido(db, loja)
    for s in ("confirmado", "separando", "pronto", "entregue"):
        pedidos.atualizar_status_pedido(db, p.id, s, AGORA)
    with pytest.raises(PedidoNaoCancelavel):
        pedidos.cancelar_pedido(db, p.id, AGORA)


@pytest.mark.parametrize("atual", ["confirmado", "separando", "pronto"])
def test_cancelar_em_qualquer_status_aberto(db, loja, atual):
    p = novo_pedido(db, loja)
    for s in ("confirmado", "separando", "pronto")[: ("confirmado", "separando", "pronto").index(atual) + 1]:
        pedidos.atualizar_status_pedido(db, p.id, s, AGORA)
    assert pedidos.cancelar_pedido(db, p.id, AGORA).status == "cancelado"


def test_cancelar_de_outro_cliente(db, loja):
    p = novo_pedido(db, loja)
    with pytest.raises(PedidoNaoEncontrado):
        pedidos.cancelar_pedido(db, p.id, AGORA, cliente_id=loja.cliente.id + 100)


def test_status_segue_o_caminho_um_passo_por_vez(db, loja):
    p = novo_pedido(db, loja)
    with pytest.raises(TransicaoInvalida):
        pedidos.atualizar_status_pedido(db, p.id, "pronto", AGORA)       # pulou passos
    assert pedidos.atualizar_status_pedido(db, p.id, "confirmado", datetime(2026, 11, 16, 12, 0)).atualizado_em \
        == "2026-11-16 12:00"
    with pytest.raises(TransicaoInvalida):
        pedidos.atualizar_status_pedido(db, p.id, "pendente", AGORA)     # voltar


def test_status_de_pedido_cancelado(db, loja):
    p = novo_pedido(db, loja)
    pedidos.cancelar_pedido(db, p.id, AGORA)
    with pytest.raises(PedidoJaCancelado):
        pedidos.atualizar_status_pedido(db, p.id, "confirmado", AGORA)


def test_pedido_inexistente(db):
    with pytest.raises(PedidoNaoEncontrado):
        pedidos.obter_pedido_detalhe(db, 999)


def test_listar_pedidos_filtros(db, loja):
    p1 = novo_pedido(db, loja)
    p2 = novo_pedido(db, loja, [item(loja.areia)])
    pedidos.cancelar_pedido(db, p1.id, AGORA)
    assert [p.id for p in pedidos.listar_pedidos(db)] == [p2.id, p1.id]           # mais novo primeiro
    assert [p.id for p in pedidos.listar_pedidos(db, abertos=True)] == [p2.id]
    assert [p.id for p in pedidos.listar_pedidos(db, status="cancelado")] == [p1.id]
    assert [p.id for p in pedidos.listar_pedidos(db, cliente_id=loja.cliente.id + 9)] == []
    assert len(pedidos.listar_pedidos(db, limite=1)) == 1


# ---------- relatorios ----------

def test_relatorio_de_vendas_sem_cancelados_e_no_periodo(db, loja):
    novo_pedido(db, loja, [item(loja.racao, 2)], agora=datetime(2026, 11, 10, 9, 0))
    novo_pedido(db, loja, [item(loja.areia, 1)], agora=datetime(2026, 11, 12, 9, 0))
    cancelado = novo_pedido(db, loja, [item(loja.racao, 1)], agora=datetime(2026, 11, 12, 10, 0))
    pedidos.cancelar_pedido(db, cancelado.id, AGORA)
    novo_pedido(db, loja, [item(loja.areia, 1)], agora=datetime(2026, 10, 31, 23, 59))  # fora do periodo

    r = relatorios.relatorio_vendas(db, date(2026, 11, 1), date(2026, 11, 12))
    assert (r.total_centavos, r.pedidos) == (2 * 18990 + 2490, 2)
    assert r.ticket_medio_centavos == (2 * 18990 + 2490) // 2
    assert [(v.produto_nome, v.quantidade, v.total_centavos) for v in r.por_produto] == [
        ("Golden Fórmula Adultos", 2, 37980), ("Areia Pipicat Classic", 1, 2490)]
    assert [(d.dia, d.total_centavos) for d in r.por_dia] == [("2026-11-10", 37980), ("2026-11-12", 2490)]


def test_relatorio_vazio(db):
    r = relatorios.relatorio_vendas(db, date(2026, 11, 1), date(2026, 11, 30))
    assert (r.total_centavos, r.pedidos, r.ticket_medio_centavos, r.por_produto, r.por_dia) == (0, 0, 0, [], [])


def test_resumo_do_painel(db, loja, dados_basicos):
    c = dados_basicos
    for status, inicio in (("agendado", "2026-11-16 14:00"), ("cancelado", "2026-11-16 15:00"),
                           ("agendado", "2026-11-17 09:00")):
        db.add(Agendamentos(cliente_id=c.cliente.id, pet_id=c.pet.id, servico_id=c.servico_consulta.id,
                            profissional_id=c.veterinario.id, data_hora_inicio=inicio,
                            data_hora_fim=inicio[:-5] + "16:00", status=status, origem="painel"))
    db.commit()
    novo_pedido(db, loja, [item(loja.racao, 1)])
    feito = novo_pedido(db, loja, [item(loja.areia, 1)])
    pedidos.cancelar_pedido(db, feito.id, AGORA)
    r = relatorios.resumo_painel(db, AGORA)
    assert r.agendamentos_hoje == 1
    assert r.pedidos_abertos == 1
    assert r.vendas_mes_centavos == 18990
    assert r.produtos_estoque_baixo == 2   # areia (2) e xampu (0); racao tem 9
    assert r.recorrencias_vencidas == 0


# ---------- relatorio de agendamentos ----------

def marcar(db, c, servico, inicio, status="agendado"):
    db.add(Agendamentos(cliente_id=c.cliente.id, pet_id=c.pet.id, servico_id=servico.id,
                        profissional_id=c.veterinario.id if servico is c.servico_consulta else c.esteticista.id,
                        data_hora_inicio=inicio, data_hora_fim=inicio[:-5] + "18:00", status=status,
                        origem="painel"))
    db.commit()


@pytest.fixture
def agenda_cheia(db, dados_basicos):
    c = dados_basicos
    marcar(db, c, c.servico_consulta, "2026-11-10 09:00", "concluido")
    marcar(db, c, c.servico_consulta, "2026-11-10 10:00", "cancelado")
    marcar(db, c, c.servico_banho, "2026-11-12 14:00", "concluido")
    marcar(db, c, c.servico_banho, "2026-11-12 15:00", "faltou")
    marcar(db, c, c.servico_banho, "2026-11-30 14:00", "agendado")
    marcar(db, c, c.servico_consulta, "2026-11-01 09:00", "agendado")    # primeiro dia do periodo
    marcar(db, c, c.servico_consulta, "2026-11-01 10:00", "agendado")
    marcar(db, c, c.servico_consulta, "2026-10-31 09:00", "concluido")   # fora do periodo
    marcar(db, c, c.servico_consulta, "2026-12-01 09:00", "agendado")    # fora do periodo
    return c


def test_relatorio_agendamentos_periodo_inclui_primeiro_e_ultimo_dia(db, agenda_cheia):
    r = relatorios.relatorio_agendamentos(db, date(2026, 11, 1), date(2026, 11, 30))
    assert r.total == 7
    assert [(x.status, x.quantidade) for x in r.por_status] == [
        ("agendado", 3), ("confirmado", 0), ("concluido", 2), ("cancelado", 1), ("faltou", 1)]
    assert [(x.dia, x.quantidade) for x in r.por_dia] == [("2026-11-01", 2), ("2026-11-10", 2), ("2026-11-12", 2),
                                                           ("2026-11-30", 1)]
    # mais agendado primeiro (Consulta 4 antes de Banho 3, mesmo o "B" vindo antes no alfabeto)
    assert [(x.servico_nome, x.quantidade) for x in r.por_servico] == [("Consulta veterinaria", 4),
                                                                      ("Banho e tosa", 3)]
    assert (r.inicio, r.fim) == ("2026-11-01", "2026-11-30")
    # seg..dom: 30/11 (seg) 1, 10/11 (ter) 2, 12/11 (qui) 2, 01/11 (dom) 2
    assert [x.quantidade for x in r.por_dia_semana] == [1, 2, 0, 2, 0, 0, 2]
    assert [x.dia_semana for x in r.por_dia_semana] == [0, 1, 2, 3, 4, 5, 6]
    assert [(x.hora, x.quantidade) for x in r.por_hora] == [(9, 2), (10, 2), (14, 2), (15, 1)]


def test_relatorio_agendamentos_filtra_por_status(db, agenda_cheia):
    r = relatorios.relatorio_agendamentos(db, date(2026, 11, 1), date(2026, 11, 30), status="concluido")
    assert r.total == 2
    assert {x.status: x.quantidade for x in r.por_status}["concluido"] == 2
    assert sum(x.quantidade for x in r.por_status) == 2
    assert [(x.servico_nome, x.quantidade) for x in r.por_servico] == [("Banho e tosa", 1),
                                                                      ("Consulta veterinaria", 1)]


def test_relatorio_agendamentos_filtra_por_servico(db, agenda_cheia):
    r = relatorios.relatorio_agendamentos(db, date(2026, 11, 1), date(2026, 11, 30),
                                          servico_id=agenda_cheia.servico_consulta.id)
    assert r.total == 4
    assert [x.servico_nome for x in r.por_servico] == ["Consulta veterinaria"]
    assert [x.dia for x in r.por_dia] == ["2026-11-01", "2026-11-10"]


def test_relatorio_agendamentos_status_e_servico_juntos(db, agenda_cheia):
    r = relatorios.relatorio_agendamentos(db, date(2026, 11, 1), date(2026, 11, 30), status="faltou",
                                          servico_id=agenda_cheia.servico_banho.id)
    assert (r.total, [x.dia for x in r.por_dia]) == (1, ["2026-11-12"])


def test_relatorio_agendamentos_vazio(db, dados_basicos):
    r = relatorios.relatorio_agendamentos(db, date(2026, 11, 1), date(2026, 11, 30))
    assert (r.total, r.por_servico, r.por_dia, r.por_hora) == (0, [], [], [])
    assert [x.quantidade for x in r.por_dia_semana] == [0] * 7
    assert [x.quantidade for x in r.por_status] == [0, 0, 0, 0, 0]
