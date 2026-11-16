"""
Testes das ferramentas da loja do bot (ia/ferramentas_loja.py) pela porta
unica executar_ferramenta/executar_acao, e do fluxo de conversa da recompra
(lembrete -> sim/nao, parar, voltar). Agora = segunda 16/11/2026 10:00.
"""

from dataclasses import replace
from datetime import date, datetime

import pytest

from app.ia import agente
from app.ia.ferramentas_loja import AVISO_SEM_RUA
from app.ia.ferramentas import DEFINICOES, PEDIDO_SIM_NAO, Contexto, executar_acao, executar_ferramenta
from app.ia.llm import RespostaLLM
from app.models import Clientes, Conversas, Enderecos, Pedidos, Produtos, Recorrencias
from app.servicos import recorrencias
from app.servicos.mensagens import registrar_entrada
from app.whatsapp import cliente_evolution, lembretes
from app.whatsapp.conversa import responder_mensagem
from app.whatsapp.payload import MensagemRecebida

AGORA = datetime(2026, 11, 16, 10, 0)


@pytest.fixture
def ctx(db, loja):
    return Contexto(db=db, cliente_id=loja.cliente.id, agora=AGORA)


def disse(ctx, texto):
    """Contexto como no bot: com o que o tutor escreveu (o numero do endereco e conferido nisso)."""
    return replace(ctx, textos_tutor=texto)


def estoque(db, produto):
    db.expire_all()
    return db.get(Produtos, produto.id).estoque


# ---------- leitura ----------

def test_listar_produtos_sem_ids_nem_estoque_exato(ctx):
    r = executar_ferramenta("listar_produtos", {}, ctx)
    golden = next(p for p in r["dados"] if p["nome"] == "Golden Fórmula Adultos")
    assert golden == {"nome": "Golden Fórmula Adultos", "categoria": "ração", "unidade": "15 kg",
                      "preco": "R$ 189,90", "disponivel": True}
    assert next(p for p in r["dados"] if p["nome"] == "Shampoo Sanol Dog")["disponivel"] is False


def test_listar_produtos_por_categoria(ctx):
    r = executar_ferramenta("listar_produtos", {"categoria": "areia"}, ctx)
    assert [p["nome"] for p in r["dados"]] == ["Areia Pipicat Classic"]


def test_meu_endereco_so_diz_bairro(db, ctx, loja):
    assert executar_ferramenta("meu_endereco", {}, ctx) == {"ok": True, "tem_endereco": True, "bairro": "Centro",
                                                               "aviso": AVISO_SEM_RUA}
    db.delete(loja.endereco)
    db.commit()
    assert executar_ferramenta("meu_endereco", {}, ctx) == {"ok": True, "tem_endereco": False}


def test_minhas_recompras(db, ctx, loja):
    assert "nao tem recompras" in executar_ferramenta("minhas_recompras", {}, ctx)["mensagem"]
    recorrencias.criar_recorrencia(db, loja.cliente.id, loja.racao.id, 2, 30, "retirada", None, AGORA)
    assert executar_ferramenta("minhas_recompras", {}, ctx)["dados"] == [
        {"produto": "Golden Fórmula Adultos", "quantidade": 2, "a_cada_dias": 30,
         "proximo_lembrete": "2026-12-16", "modalidade": "retirada"}]


# ---------- pedir produto ----------

def test_pedir_produto_retirada_prepara_e_executa(db, ctx, loja):
    r = executar_ferramenta("pedir_produto", {"produto": "golden", "quantidade": 2, "entrega_tipo": "retirada"}, ctx)
    assert r["ok"] is True
    for trecho in ("Confirma o pedido?", "2x Golden Fórmula Adultos (15 kg)", "R$ 379,80", "Retirada na loja",
                   "não recebe pagamentos", PEDIDO_SIM_NAO):
        assert trecho in r["resumo"]
    assert r["acao_pendente"] == {"acao": "pedir_produto", "args": {
        "produto_id": loja.racao.id, "quantidade": 2, "entrega_tipo": "retirada", "endereco_id": None}}
    assert db.query(Pedidos).count() == 0 and estoque(db, loja.racao) == 10

    texto = executar_acao(r["acao_pendente"], ctx)
    assert "Pedido #" in texto and "R$ 379,80" in texto and "retirar na loja" in texto
    p = db.query(Pedidos).one()
    assert (p.origem, p.entrega_tipo, p.cliente_id) == ("whatsapp", "retirada", loja.cliente.id)
    assert estoque(db, loja.racao) == 8


def test_pedir_produto_com_nome_copiado_da_lista(db, ctx, loja):
    """Bug real: a IA mandou "Tapete ... (30 un)" e o pedido travou em loop."""
    r = executar_ferramenta("pedir_produto", {"produto": "Areia Pipicat Classic (4 kg)",
                                              "entrega_tipo": "entrega"}, ctx)
    assert r["acao_pendente"]["args"]["produto_id"] == loja.areia.id
    assert "1x Areia Pipicat Classic (4 kg)" in r["resumo"]


def test_pedir_produto_entrega_usa_endereco_padrao(db, ctx, loja):
    r = executar_ferramenta("pedir_produto", {"produto": "pipicat", "entrega_tipo": "entrega"}, ctx)
    assert "Entrega em: Rua das Flores, 123 - Centro" in r["resumo"]
    assert r["acao_pendente"]["args"]["endereco_id"] == loja.endereco.id
    executar_acao(r["acao_pendente"], ctx)
    assert db.query(Pedidos).one().endereco_id == loja.endereco.id


def test_pedir_entrega_sem_endereco_pede_cadastro(db, ctx, loja):
    db.delete(loja.endereco)
    db.commit()
    r = executar_ferramenta("pedir_produto", {"produto": "golden", "entrega_tipo": "entrega"}, ctx)
    assert r["ok"] is False and "cadastrar_endereco" in r["mensagem"]


def test_pedir_sem_estoque_nem_prepara(ctx):
    r = executar_ferramenta("pedir_produto", {"produto": "sanol", "entrega_tipo": "retirada"}, ctx)
    assert r["ok"] is False and "Sem estoque" in r["mensagem"]
    r = executar_ferramenta("pedir_produto", {"produto": "pipicat", "quantidade": 3, "entrega_tipo": "retirada"}, ctx)
    assert r["ok"] is False


def test_estoque_acabou_entre_o_resumo_e_o_sim(db, ctx, loja):
    r = executar_ferramenta("pedir_produto", {"produto": "pipicat", "quantidade": 2, "entrega_tipo": "retirada"}, ctx)
    loja.areia.estoque = 1
    db.commit()
    assert "acabou" in executar_acao(r["acao_pendente"], ctx)
    assert db.query(Pedidos).count() == 0


@pytest.mark.parametrize("args", [
    {"produto": "golden", "entrega_tipo": "delivery"},
    {"produto": "golden", "quantidade": 0, "entrega_tipo": "retirada"},
    {"produto": "golden", "quantidade": 50, "entrega_tipo": "retirada"},
    {"produto_id": 1, "entrega_tipo": "retirada"},
    {"produto": "golden", "entrega_tipo": "retirada", "cliente_id": 2},
    {"produto": "golden", "entrega_tipo": "retirada", "endereco_id": 2},
])
def test_pedir_produto_argumentos_invalidos(ctx, args):
    assert executar_ferramenta("pedir_produto", args, ctx)["ok"] is False


def test_pedir_produto_inexistente(ctx):
    r = executar_ferramenta("pedir_produto", {"produto": "royal canin", "entrega_tipo": "retirada"}, ctx)
    assert r["ok"] is False and "listar_produtos" in r["mensagem"]


# ---------- recompra ----------

def test_criar_recompra_prepara_e_executa(db, ctx, loja):
    r = executar_ferramenta("criar_recompra", {"produto": "golden", "intervalo_dias": 30, "entrega_tipo": "entrega",
                                               "pet": "rex"}, ctx)
    for trecho in ("Confirma a recompra automática?", "1x Golden Fórmula Adultos (15 kg) do Rex",
                   "A cada 30 dias", "R$ 189,90 por vez", "Entrega em:", "1º lembrete em 16/12", PEDIDO_SIM_NAO):
        assert trecho in r["resumo"]
    assert db.query(Recorrencias).count() == 0
    texto = executar_acao(r["acao_pendente"], ctx)
    assert "Recompra criada" in texto and "16/12" in texto and "*parar*" in texto
    rec = db.query(Recorrencias).one()
    assert (rec.intervalo_dias, rec.entrega_tipo, rec.endereco_id, rec.pet_id, rec.proxima_data) == (
        30, "entrega", loja.endereco.id, loja.pet.id, "2026-12-16")


@pytest.mark.parametrize("intervalo", [3, 200])
def test_recompra_intervalo_fora_do_limite(ctx, intervalo):
    r = executar_ferramenta("criar_recompra", {"produto": "golden", "intervalo_dias": intervalo,
                                               "entrega_tipo": "retirada"}, ctx)
    assert r == {"ok": False, "mensagem": "Argumentos invalidos: intervalo_dias"}


def test_cancelar_recompra_pelo_nome_do_produto(db, ctx, loja):
    rec = recorrencias.criar_recorrencia(db, loja.cliente.id, loja.racao.id, 1, 30, "retirada", None, AGORA)
    r = executar_ferramenta("cancelar_recompra", {"produto": "golden"}, ctx)
    assert r["acao_pendente"] == {"acao": "cancelar_recompra", "args": {"recorrencia_id": rec.id}}
    assert "cancelada" in executar_acao(r["acao_pendente"], ctx)
    assert db.get(Recorrencias, rec.id).ativa == 0


def test_cancelar_recompra_inexistente_ou_de_outro(db, ctx, loja):
    assert executar_ferramenta("cancelar_recompra", {"produto": "golden"}, ctx)["ok"] is False
    outro = Clientes(nome="Bruno", telefone="5511900000002")
    db.add(outro)
    db.commit()
    rec_b = recorrencias.criar_recorrencia(db, outro.id, loja.racao.id, 1, 30, "retirada", None, AGORA)
    assert executar_ferramenta("cancelar_recompra", {"produto": "golden"}, ctx)["ok"] is False
    texto = executar_acao({"acao": "cancelar_recompra", "args": {"recorrencia_id": rec_b.id}}, ctx)
    assert texto.startswith("Não consegui concluir") and db.get(Recorrencias, rec_b.id).ativa == 1


# ---------- endereco ----------

def test_cadastrar_endereco_vira_padrao(db, ctx, loja):
    r = executar_ferramenta("cadastrar_endereco", {"rua": "Av. Paulista", "numero": "1000", "bairro": "Bela Vista",
                                                   "cidade": "São Paulo", "uf": "sp", "complemento": "ap 12"}, disse(ctx, "Av. Paulista 1000 ap 12"))
    assert "Av. Paulista, 1000 (ap 12)" in r["resumo"] and "Bela Vista - São Paulo/SP" in r["resumo"]
    assert "salvo" in executar_acao(r["acao_pendente"], ctx)
    novo = db.query(Enderecos).filter(Enderecos.rua == "Av. Paulista").one()
    db.expire_all()
    assert (novo.padrao, db.get(Enderecos, loja.endereco.id).padrao) == (1, 0)


@pytest.mark.parametrize("args", [
    {"rua": "R", "numero": "1", "bairro": "B", "cidade": "C", "uf": "SPX"},
    {"rua": "R", "numero": "1", "bairro": "B", "cidade": "C"},
    {"rua": "", "numero": "1", "bairro": "B", "cidade": "C", "uf": "SP"},
])
def test_cadastrar_endereco_invalido(ctx, args):
    assert executar_ferramenta("cadastrar_endereco", args, ctx)["ok"] is False


def cep_falso(monkeypatch, rua="Alameda Barão de Piracicaba", bairro="Campos Elíseos"):
    """BrasilAPI falsa que 'acha' o CEP; guarda os CEPs consultados."""
    from app import cep
    consultados = []

    def consultar(valor, **k):
        consultados.append(valor)
        return cep.EnderecoDoCep(cep="01216011", rua=rua, bairro=bairro, cidade="São Paulo", uf="SP")
    monkeypatch.setattr(cep, "consultar_cep", consultar)
    return consultados


def test_endereco_completado_pelo_cep(db, ctx, loja, monkeypatch):
    consultados = cep_falso(monkeypatch)
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01216-011", "numero": "210", "complemento": "ap 3"}, disse(ctx, "01216-011 210 ap 3"))
    assert consultados == ["01216-011"]
    assert "Alameda Barão de Piracicaba, 210 (ap 3)" in r["resumo"]
    assert "Campos Elíseos - São Paulo/SP" in r["resumo"]
    executar_acao(r["acao_pendente"], ctx)
    novo = db.query(Enderecos).filter(Enderecos.numero == "210").one()
    assert (novo.cep, novo.bairro, novo.padrao) == ("01216011", "Campos Elíseos", 1)


def test_cep_vale_mais_que_o_palpite_da_ia(ctx, monkeypatch):
    cep_falso(monkeypatch)
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01216011", "numero": "210", "rua": "Rua Inventada",
                                                   "bairro": "Bela Vista", "cidade": "Santos", "uf": "RJ"}, disse(ctx, "cep 01216011 numero 210"))
    assert "Alameda Barão de Piracicaba" in r["resumo"] and "Campos Elíseos - São Paulo/SP" in r["resumo"]
    assert "Inventada" not in r["resumo"] and "Bela Vista" not in r["resumo"]


def test_cep_sem_rua_usa_a_rua_do_tutor(ctx, monkeypatch):
    cep_falso(monkeypatch, rua=None, bairro=None)
    sem_rua = executar_ferramenta("cadastrar_endereco", {"cep": "01216011", "numero": "5"}, ctx)
    assert sem_rua["ok"] is False and "rua" in sem_rua["mensagem"]
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01216011", "numero": "5", "rua": "Rua do Sítio",
                                                   "bairro": "Centro"}, disse(ctx, "Rua do Sítio 5"))
    assert "Rua do Sítio, 5" in r["resumo"] and "Centro - São Paulo/SP" in r["resumo"]


def test_cep_falhou_pede_o_endereco_sem_explicar(ctx):
    """conftest: a BrasilAPI 'nao da' (fora do ar ou CEP nao encontrado)."""
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01216011", "numero": "210"}, ctx)
    assert r["ok"] is False
    assert "rua" in r["mensagem"] and "SEM explicar" in r["mensagem"]
    assert "api" not in r["mensagem"].lower()


def test_remediacao_usa_o_endereco_que_o_tutor_escreveu(db, ctx, loja):
    r = executar_ferramenta("cadastrar_endereco", {"cep": "20040-020", "numero": "210", "rua": "Alameda X",
                                                   "bairro": "Centro", "cidade": "Rio de Janeiro", "uf": "rj"}, disse(ctx, "20040-020 210"))
    assert "Alameda X, 210" in r["resumo"] and "Centro - Rio de Janeiro/RJ" in r["resumo"]
    executar_acao(r["acao_pendente"], ctx)
    assert db.query(Enderecos).filter(Enderecos.rua == "Alameda X").one().cep == "20040020"


def test_definicoes_da_loja_estao_no_bot():
    nomes = {d["function"]["name"] for d in DEFINICOES}
    assert {"listar_produtos", "pedir_produto", "criar_recompra", "cancelar_recompra", "minhas_recompras",
            "cadastrar_endereco", "meu_endereco"} <= nomes


# ---------- conversa: lembrete -> sim/nao, parar e voltar ----------

_seq = iter(range(10_000))


def nao_deve_chamar(m, f):
    raise AssertionError("o LLM nao deveria ser chamado")


def enviar(db, telefone, texto, conversar=nao_deve_chamar):
    msg = MensagemRecebida(f"L{next(_seq)}", telefone, "texto", texto)
    registrar_entrada(db, msg.id_externo, telefone, texto, AGORA)
    return responder_mensagem(db, msg, AGORA, conversar=conversar)


@pytest.fixture
def lembrete_enviado(db, loja, monkeypatch):
    monkeypatch.setattr(cliente_evolution, "enviar_texto", lambda tel, txt: None)
    rec = recorrencias.criar_recorrencia(db, loja.cliente.id, loja.racao.id, 1, 30, "retirada", None, AGORA,
                                         primeira_data=date(2026, 11, 16))
    assert lembretes.rodar_lembretes(db, AGORA).enviados == 1
    return rec


def test_sim_ao_lembrete_cria_pedido_de_recorrencia(db, loja, lembrete_enviado):
    texto = enviar(db, loja.cliente.telefone, "sim")
    assert "Pedido #" in texto
    p = db.query(Pedidos).one()
    assert (p.origem, p.recorrencia_id) == ("recorrencia", lembrete_enviado.id)


def test_nao_ao_lembrete_nao_cria_pedido(db, loja, lembrete_enviado):
    assert "não fiz o pedido desta vez" in enviar(db, loja.cliente.telefone, "não")
    assert db.query(Pedidos).count() == 0


@pytest.mark.parametrize("acao, trecho", [
    ("agendar", "não agendei. O que quer mudar"),
    ("cancelar_agendamento", "continua marcado"),
    ("cadastrar_pet", "dados do pet de novo"),
    ("pedir_produto", "não fiz o pedido. O que quer mudar"),
    ("criar_recompra", "não criei a recompra"),
    ("cancelar_recompra", "não cancelei a recompra"),
    ("cadastrar_endereco", "endereço de novo"),
    ("pedido_recorrencia", "desta vez"),
    ("acao_desconhecida", "não fiz nada"),
])
def test_nao_responde_conforme_a_acao(db, loja, acao, trecho):
    """'Nao' nunca grava; o bot diz o que nao fez e pergunta o que corrigir."""
    from app.servicos.conversas import obter_ou_criar_conversa, salvar_conversa
    tel = loja.cliente.telefone
    conversa = obter_ou_criar_conversa(db, tel, AGORA)
    salvar_conversa(db, conversa, "confirmar", {"pendente": {"acao": acao, "args": {}}},
                    AGORA, cliente_id=loja.cliente.id)
    antes = (db.query(Enderecos).count(), db.query(Pedidos).count(), db.query(Recorrencias).count())

    assert trecho in enviar(db, tel, "não")
    assert (db.query(Enderecos).count(), db.query(Pedidos).count(), db.query(Recorrencias).count()) == antes
    assert db.query(Conversas).one().etapa == "livre"  # a proxima mensagem vai para a IA


def test_parar_desliga_lembretes_e_descarta_o_pendente(db, loja, lembrete_enviado):
    texto = enviar(db, loja.cliente.telefone, "Parar")
    assert "não vou mais enviar lembretes" in texto
    db.expire_all()
    assert db.get(Clientes, loja.cliente.id).aceita_lembretes == 0
    assert db.query(Conversas).one().etapa == "livre"
    falso = lambda m, f: RespostaLLM("Ok!", [], {})  # noqa: E731
    enviar(db, loja.cliente.telefone, "sim", conversar=falso)     # "sim" agora nao executa nada
    assert db.query(Pedidos).count() == 0


def test_parar_nao_descarta_outra_acao_pendente(db, loja):
    from app.servicos.conversas import obter_ou_criar_conversa, salvar_conversa
    conversa = obter_ou_criar_conversa(db, loja.cliente.telefone, AGORA)
    salvar_conversa(db, conversa, "confirmar", {"pendente": {"acao": "agendar", "args": {}}}, AGORA)
    enviar(db, loja.cliente.telefone, "parar")
    assert db.query(Conversas).one().etapa == "confirmar"


def test_voltar_religa_so_quem_tinha_parado(db, loja):
    enviar(db, loja.cliente.telefone, "parar")
    assert "religados" in enviar(db, loja.cliente.telefone, "voltar")
    db.expire_all()
    assert db.get(Clientes, loja.cliente.id).aceita_lembretes == 1
    # quem nunca parou: "voltar" vai para a IA normalmente
    falso = lambda m, f: RespostaLLM("Voltar para onde? 🙂", [], {})  # noqa: E731
    assert enviar(db, loja.cliente.telefone, "voltar", conversar=falso) == "Voltar para onde? 🙂"


def test_parar_no_meio_de_frase_vai_para_a_ia(db, loja):
    falso = lambda m, f: RespostaLLM("Claro!", [], {})  # noqa: E731
    enviar(db, loja.cliente.telefone, "nao quero parar de comprar", conversar=falso)
    db.expire_all()
    assert db.get(Clientes, loja.cliente.id).aceita_lembretes == 1


def test_trava_pega_pedido_falso_da_ia():
    assert agente.aviso_para("Pedido feito! Já separei sua ração.") == agente.AVISO_ACAO_FALSA
    assert agente.aviso_para("Sua recompra foi criada.") == agente.AVISO_ACAO_FALSA
    assert agente.aviso_para("Endereço salvo!") == agente.AVISO_ACAO_FALSA
    assert agente.aviso_para("Temos a Golden por R$ 189,90. Quer pedir?") is None


def test_cep_sem_numero_pede_so_o_numero(ctx, monkeypatch):
    cep_falso(monkeypatch)
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01216011"}, ctx)
    assert r["ok"] is False and "numero" in r["mensagem"] and "Campos Elíseos" in r["mensagem"]
    assert "Alameda" not in r["mensagem"]  # a rua nao vai para a IA


def test_remediacao_sem_numero_tambem_pede_o_numero(ctx):
    r = executar_ferramenta("cadastrar_endereco", {"rua": "Rua A", "bairro": "Centro", "cidade": "Santos",
                                                   "uf": "SP"}, ctx)
    assert r["ok"] is False and "numero" in r["mensagem"] and "Centro" in r["mensagem"]


def test_meus_pedidos(db, ctx, loja):
    assert "ainda nao fez pedidos" in executar_ferramenta("meus_pedidos", {}, ctx)["mensagem"]
    r = executar_ferramenta("pedir_produto", {"produto": "golden", "quantidade": 2, "entrega_tipo": "entrega"}, ctx)
    executar_acao(r["acao_pendente"], ctx)
    dados = executar_ferramenta("meus_pedidos", {}, ctx)["dados"]
    assert len(dados) == 1
    d = dados[0]
    assert (d["status"], d["modalidade"], d["itens"]) == ("pendente", "entrega", [f"2x {loja.racao.nome}"])
    assert d["total"].startswith("R$") and len(d["feito_em"]) == 16
    assert "endereco" not in d  # o endereco nunca vai para a IA


def test_meus_pedidos_so_do_tutor_e_no_maximo_5(db, ctx, loja):
    from app.servicos import pedidos as servico
    from app.schemas import ItemPedidoEntrada
    for _ in range(6):
        servico.criar_pedido(db, ctx.cliente_id, [ItemPedidoEntrada(produto_id=loja.racao.id, quantidade=1)],
                             "retirada", None, "painel", AGORA)
    dados = executar_ferramenta("meus_pedidos", {}, ctx)["dados"]
    assert len(dados) == 5 and dados[0]["numero"] > dados[-1]["numero"]
    outro = Contexto(db, ctx.cliente_id + 999, AGORA)
    assert executar_ferramenta("meus_pedidos", {}, outro)["dados"] == []


# ---------- numero inventado, rua inventada e retomar o pedido ----------

@pytest.mark.parametrize("valor, textos, esperado", [
    ("498", "01214000 498 casa 1", True),
    ("123", "01214000", False),          # nao vale dentro do CEP
    ("12", "numero 123", False),         # nem pedaco de outro numero
    ("23", "numero 123", False),         # nem o fim de outro numero
    ("10+", "casa 100", False),          # caractere especial e texto, nao regra
    ("S/N", "rua tal, s/n", True),
    ("10A", "casa 10a", True),
    ("498", "", False),
])
def test_tutor_escreveu(ctx, valor, textos, esperado):
    from app.ia.ferramentas_loja import tutor_escreveu
    assert tutor_escreveu(valor, disse(ctx, textos)) is esperado


def test_numero_inventado_pela_ia_vira_pergunta(ctx, monkeypatch):
    """Bug real: o tutor mandou so o CEP e a IA inventou o numero 123."""
    cep_falso(monkeypatch)
    r = executar_ferramenta("cadastrar_endereco", {"cep": "01214000", "numero": "123"}, disse(ctx, "01214000"))
    assert r["ok"] is False and "numero" in r["mensagem"]


def _conversa_confirmando_endereco(db, loja):
    from app.servicos.conversas import obter_ou_criar_conversa, salvar_conversa
    args = {"rua": "Rua A", "numero": "1", "bairro": "Centro", "cidade": "Santos", "uf": "SP"}
    conversa = obter_ou_criar_conversa(db, loja.cliente.telefone, AGORA)
    salvar_conversa(db, conversa, "confirmar", {"pendente": {"acao": "cadastrar_endereco", "args": args}},
                    AGORA, cliente_id=loja.cliente.id)


def test_endereco_salvo_ja_continua_o_pedido(db, loja):
    from app.ia.llm import ChamadaFerramenta
    from app.whatsapp.conversa import AVISO_RETOMAR
    _conversa_confirmando_endereco(db, loja)
    recebido = []

    def llm(mensagens, ferramentas, **opcoes):
        recebido.append([dict(m) for m in mensagens])  # copia: o agente continua a lista
        return RespostaLLM(None, [ChamadaFerramenta("c1", "pedir_produto", {
            "produto": "golden", "quantidade": 1, "entrega_tipo": "entrega"})], {})

    texto = enviar(db, loja.cliente.telefone, "sim", conversar=llm)
    assert texto.startswith("Endereço salvo!") and "Confirma o pedido?" in texto
    assert recebido[0][-1] == {"role": "user", "content": AVISO_RETOMAR}
    conversa = db.query(Conversas).one()
    assert conversa.etapa == "confirmar" and '"pedir_produto"' in conversa.dados_json
    assert db.query(Pedidos).count() == 0  # o pedido ainda espera o "sim"


def test_endereco_salvo_sem_pedido_em_andamento(db, loja):
    _conversa_confirmando_endereco(db, loja)
    llm = lambda m, f, **o: RespostaLLM("Posso ajudar em algo mais?", [], {})
    texto = enviar(db, loja.cliente.telefone, "sim", conversar=llm)
    assert texto == "Endereço salvo! 🏠 Ele será usado nas suas entregas.\n\nPosso ajudar em algo mais?"
    assert db.query(Conversas).one().etapa == "livre"


def test_endereco_salvo_e_ia_fora_do_ar(db, loja):
    from app.ia.llm import ErroLLM
    from app.ia.ferramentas_loja import ENDERECO_SALVO
    _conversa_confirmando_endereco(db, loja)

    def cai(m, f, **o):
        raise ErroLLM("fora")
    assert enviar(db, loja.cliente.telefone, "sim", conversar=cai) == ENDERECO_SALVO
    assert db.query(Enderecos).filter(Enderecos.rua == "Rua A").count() == 1


def test_endereco_nao_salvo_nao_chama_a_ia(db, loja):
    _conversa_confirmando_endereco(db, loja)
    assert "endereço de novo" in enviar(db, loja.cliente.telefone, "não")  # nao_deve_chamar: sem IA
