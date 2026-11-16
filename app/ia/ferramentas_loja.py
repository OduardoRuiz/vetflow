"""
Ferramentas da LOJA para o bot: produtos, pedido avulso, recompra recorrente
e endereco de entrega. Mesmas regras das ferramentas da agenda:
- o LLM fala por NOMES (produto) e nunca manda ids nem cliente_id;
- as de acao so PREPARAM (resumo montado pelo codigo) e gravam depois do "sim";
- tudo chama os MESMOS servicos do painel.
Entrega usa sempre o endereco PADRAO do tutor; o endereco nunca vai para o LLM
(so "tem ou nao tem" e o bairro). Rua/bairro/cidade vem do CEP (app/cep.py),
direto para o resumo montado pelo codigo.
"""

import re
from datetime import timedelta
from typing import Literal

from pydantic import Field, ValidationError

from app import cep
from app.erros import EstoqueInsuficiente, ErroDeNegocio, EnderecoObrigatorio, RecorrenciaNaoEncontrada
from app.ia.comum import PEDIDO_SIM_NAO, ArgsBase, Contexto, formatar_reais
from app.schemas import EnderecoEntrada, ItemPedidoEntrada
from app.servicos import enderecos, pedidos, pets, produtos, recorrencias
from app.servicos.nomes import escolher_por_nome

CATEGORIAS = {"racao": "ração", "areia": "areia", "higiene": "higiene", "outro": "outros"}
PAGAMENTO = "Pagamento na entrega ou na retirada (o bot não recebe pagamentos)."
AVISO_SEM_RUA = "Voce NAO sabe a rua nem o numero: nunca os cite. O endereco completo aparece no resumo."
ENDERECO_SALVO ="Endereço salvo! 🏠 Ele será usado nas suas entregas."


# ---------- argumentos que o LLM pode mandar ----------

class ArgsListarProdutos(ArgsBase):
    categoria: Literal["racao", "areia", "higiene", "outro"] | None = None


class ArgsVazio(ArgsBase):
    pass


class ArgsPedirProduto(ArgsBase):
    produto: str = Field(min_length=1, max_length=80)
    quantidade: int = Field(default=1, ge=1, le=20)
    entrega_tipo: Literal["entrega", "retirada"]


class ArgsCriarRecompra(ArgsBase):
    produto: str = Field(min_length=1, max_length=80)
    quantidade: int = Field(default=1, ge=1, le=20)
    intervalo_dias: int = Field(ge=7, le=120)
    entrega_tipo: Literal["entrega", "retirada"]
    pet: str | None = Field(default=None, max_length=40)


class ArgsCancelarRecompra(ArgsBase):
    produto: str = Field(min_length=1, max_length=80)


class ArgsCadastrarEndereco(ArgsBase):
    """Normal: CEP + numero (+ complemento); rua/bairro/cidade/UF so na remediacao (CEP nao deu)."""
    cep: str | None = Field(default=None, max_length=10)
    numero: str | None = Field(default=None, min_length=1, max_length=20)  # sem numero: o bot pede
    complemento: str | None = Field(default=None, max_length=80)
    rua: str | None = Field(default=None, min_length=1, max_length=120)
    bairro: str | None = Field(default=None, max_length=80)
    cidade: str | None = Field(default=None, min_length=1, max_length=80)
    uf: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")


# ---------- o que fica na acao pendente (ids resolvidos pelo CODIGO) ----------

class PendentePedido(ArgsBase):
    produto_id: int
    quantidade: int = Field(ge=1)
    entrega_tipo: Literal["entrega", "retirada"]
    endereco_id: int | None = None


class PendenteRecompra(PendentePedido):
    intervalo_dias: int = Field(ge=1)
    pet_id: int | None = None


class PendenteRecorrencia(ArgsBase):
    recorrencia_id: int


# ---------- apoio ----------

def _entrega_do_tutor(ctx: Contexto, entrega_tipo: str):
    """(endereco_id, texto da modalidade) para o resumo; entrega sem endereco -> erro com dica."""
    if entrega_tipo == "retirada":
        return None, "Retirada na loja"
    padrao = enderecos.obter_endereco_padrao(ctx.db, ctx.cliente_id)
    if padrao is None:
        raise EnderecoObrigatorio("O tutor nao tem endereco cadastrado. Peca o endereco e use cadastrar_endereco.")
    return padrao.id, f"Entrega em: {pedidos.texto_endereco(padrao)}"


def _produto_com_estoque(ctx: Contexto, nome: str, quantidade: int):
    produto = produtos.buscar_produto_por_nome(ctx.db, nome)
    if produto.estoque < quantidade:
        raise EstoqueInsuficiente(f"Sem estoque suficiente de {produto.nome} agora.")
    return produto


# ---------- leitura ----------

def _listar_produtos(ctx: Contexto, args: ArgsListarProdutos) -> dict:
    dados = [{"nome": p.nome, "categoria": CATEGORIAS[p.categoria], "unidade": p.unidade,
              "preco": formatar_reais(p.preco_centavos), "disponivel": p.estoque > 0}
             for p in produtos.listar_produtos(ctx.db, categoria=args.categoria)]
    return {"ok": True, "dados": dados}


def _meu_endereco(ctx: Contexto, args: ArgsVazio) -> dict:
    padrao = enderecos.obter_endereco_padrao(ctx.db, ctx.cliente_id)
    if padrao is None:
        return {"ok": True, "tem_endereco": False}
    return {"ok": True, "tem_endereco": True, "bairro": padrao.bairro or padrao.cidade,
            "aviso": AVISO_SEM_RUA}


def _minhas_recompras(ctx: Contexto, args: ArgsVazio) -> dict:
    dados = [{"produto": r.produto_nome, "quantidade": r.quantidade, "a_cada_dias": r.intervalo_dias,
              "proximo_lembrete": r.proxima_data, "modalidade": r.entrega_tipo}
             for r in recorrencias.listar_recorrencias(ctx.db, cliente_id=ctx.cliente_id)]
    if not dados:
        return {"ok": True, "dados": [], "mensagem": "O tutor nao tem recompras ativas."}
    return {"ok": True, "dados": dados}


def _meus_pedidos(ctx: Contexto, args: ArgsVazio) -> dict:
    """Ultimos 5 pedidos do tutor (sem endereco: so a modalidade)."""
    dados = [{"numero": p.id, "feito_em": p.criado_em, "status": p.status, "modalidade": p.entrega_tipo,
              "itens": [f"{i.quantidade}x {i.produto_nome}" for i in p.itens],
              "total": formatar_reais(p.total_centavos)}
             for p in pedidos.listar_pedidos(ctx.db, cliente_id=ctx.cliente_id, limite=5)]
    if not dados:
        return {"ok": True, "dados": [], "mensagem": "O tutor ainda nao fez pedidos na loja."}
    return {"ok": True, "dados": dados}


# ---------- acoes: so PREPARAM ----------

def _preparar_pedido(ctx: Contexto, args: ArgsPedirProduto) -> dict:
    produto = _produto_com_estoque(ctx, args.produto, args.quantidade)
    endereco_id, modalidade = _entrega_do_tutor(ctx, args.entrega_tipo)
    resumo = (
        "Confirma o pedido?\n"
        f"• {args.quantidade}x {produtos.nome_com_unidade(produto)}\n"
        f"• Total: {formatar_reais(produto.preco_centavos * args.quantidade)}\n"
        f"• {modalidade}\n"
        f"_{PAGAMENTO}_\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    pendente = PendentePedido(produto_id=produto.id, quantidade=args.quantidade,
                              entrega_tipo=args.entrega_tipo, endereco_id=endereco_id)
    return {"ok": True, "acao_pendente": {"acao": "pedir_produto", "args": pendente.model_dump()}, "resumo": resumo}


def _preparar_recompra(ctx: Contexto, args: ArgsCriarRecompra) -> dict:
    produto = produtos.buscar_produto_por_nome(ctx.db, args.produto)
    endereco_id, modalidade = _entrega_do_tutor(ctx, args.entrega_tipo)
    pet = pets.buscar_pet_por_nome(ctx.db, ctx.cliente_id, args.pet) if args.pet else None
    primeiro = ctx.agora.date() + timedelta(days=args.intervalo_dias)
    do_pet = f" do {pet.nome}" if pet else ""
    resumo = (
        "Confirma a recompra automática?\n"
        f"• {args.quantidade}x {produtos.nome_com_unidade(produto)}{do_pet}\n"
        f"• A cada {args.intervalo_dias} dias ({formatar_reais(produto.preco_centavos * args.quantidade)} por vez)\n"
        f"• {modalidade}\n"
        f"• 1º lembrete em {primeiro:%d/%m}: eu pergunto antes de cada pedido\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    pendente = PendenteRecompra(produto_id=produto.id, quantidade=args.quantidade, entrega_tipo=args.entrega_tipo,
                                endereco_id=endereco_id, intervalo_dias=args.intervalo_dias,
                                pet_id=pet.id if pet else None)
    return {"ok": True, "acao_pendente": {"acao": "criar_recompra", "args": pendente.model_dump()}, "resumo": resumo}


def _preparar_cancelar_recompra(ctx: Contexto, args: ArgsCancelarRecompra) -> dict:
    ativas = recorrencias.listar_recorrencias(ctx.db, cliente_id=ctx.cliente_id)
    alvo = escolher_por_nome(ativas, args.produto, lambda r: r.produto_nome)
    if alvo is None:
        raise RecorrenciaNaoEncontrada("Nenhuma recompra ativa desse produto. Consulte minhas_recompras.")
    resumo = (
        "Confirma o cancelamento da recompra?\n"
        f"• {alvo.quantidade}x {alvo.produto_nome}, a cada {alvo.intervalo_dias} dias\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    pendente = PendenteRecorrencia(recorrencia_id=alvo.id)
    return {"ok": True, "acao_pendente": {"acao": "cancelar_recompra", "args": pendente.model_dump()},
            "resumo": resumo}


PECA_ENDERECO_COMPLETO = (
    "Nao foi possivel completar o endereco pelo CEP. Peca ao tutor, SEM explicar o motivo, a rua, "
    "o bairro, a cidade e a UF (e confira o CEP); depois chame cadastrar_endereco de novo com tudo.")


def tutor_escreveu(valor: str, ctx: Contexto) -> bool:
    """O valor aparece, como palavra inteira, nas mensagens recentes do tutor? ("123" nao vale dentro de um CEP)."""
    padrao = rf"(?<![0-9A-Za-z]){re.escape(valor.strip())}(?![0-9A-Za-z])"
    return re.search(padrao, ctx.textos_tutor, flags=re.IGNORECASE) is not None


def _preparar_endereco(ctx: Contexto, args: ArgsCadastrarEndereco) -> dict:
    """
    O CODIGO completa rua, bairro, cidade e UF pelo CEP (BrasilAPI). Se o CEP
    nao der (invalido, nao encontrado ou API fora), usa o endereco que o tutor
    escreveu; se ele ainda nao escreveu, a IA pede (remediacao, sem explicar).
    """
    do_cep = cep.consultar_cep(args.cep)
    if do_cep is not None and (do_cep.rua or args.rua):
        rua, bairro, cidade, uf = do_cep.rua or args.rua, do_cep.bairro or args.bairro, do_cep.cidade, do_cep.uf
        cep_final = do_cep.cep
    elif args.rua and args.cidade and args.uf:
        rua, bairro, cidade, uf = args.rua, args.bairro, args.cidade, args.uf.upper()
        cep_final = cep.limpar_cep(args.cep)
    else:
        return {"ok": False, "mensagem": PECA_ENDERECO_COMPLETO}
    if not args.numero or not tutor_escreveu(args.numero, ctx):
        # Sem numero, ou numero que o tutor NAO escreveu (a IA inventou "123"): pede o numero.
        return {"ok": False, "mensagem": (
            f"Falta so o numero do endereco (bairro {bairro or cidade}). Peca ao tutor o numero e o "
            "complemento (se tiver) e chame cadastrar_endereco de novo com os mesmos dados.")}
    entrada = EnderecoEntrada(rua=rua, numero=args.numero, bairro=bairro, cidade=cidade, uf=uf,
                              complemento=args.complemento, cep=cep_final)
    complemento = f" ({entrada.complemento})" if entrada.complemento else ""
    resumo = (
        "Confirma o endereço de entrega?\n"
        f"• {entrada.rua}, {entrada.numero}{complemento}\n"
        f"• {entrada.bairro} - {entrada.cidade}/{entrada.uf}\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    return {"ok": True, "acao_pendente": {"acao": "cadastrar_endereco", "args": entrada.model_dump()},
            "resumo": resumo}


FERRAMENTAS_LOJA = {
    "listar_produtos": (ArgsListarProdutos, _listar_produtos),
    "meu_endereco": (ArgsVazio, _meu_endereco),
    "minhas_recompras": (ArgsVazio, _minhas_recompras),
    "meus_pedidos": (ArgsVazio, _meus_pedidos),
    "pedir_produto": (ArgsPedirProduto, _preparar_pedido),
    "criar_recompra": (ArgsCriarRecompra, _preparar_recompra),
    "cancelar_recompra": (ArgsCancelarRecompra, _preparar_cancelar_recompra),
    "cadastrar_endereco": (ArgsCadastrarEndereco, _preparar_endereco),
}


# ---------- execucao depois do "sim" ----------

def _texto_pedido(pedido) -> str:
    entrega = "Vamos separar e levar até você 🛵" if pedido.entrega_tipo == "entrega" else "Vamos separar para você retirar na loja 🛍️"
    return f"Pedido #{pedido.id} feito! ✅ Total {formatar_reais(pedido.total_centavos)}. {entrega}\n_{PAGAMENTO}_"


def _executar_pedido(ctx: Contexto, args: PendentePedido) -> str:
    feito = pedidos.criar_pedido(ctx.db, ctx.cliente_id,
                                 [ItemPedidoEntrada(produto_id=args.produto_id, quantidade=args.quantidade)],
                                 args.entrega_tipo, args.endereco_id, "whatsapp", ctx.agora)
    return _texto_pedido(feito)


def _executar_recompra(ctx: Contexto, args: PendenteRecompra) -> str:
    rec = recorrencias.criar_recorrencia(ctx.db, ctx.cliente_id, args.produto_id, args.quantidade,
                                         args.intervalo_dias, args.entrega_tipo, args.endereco_id, ctx.agora,
                                         pet_id=args.pet_id)
    data = f"{rec.proxima_data[8:10]}/{rec.proxima_data[5:7]}"
    return (f"Recompra criada! 🔁 Vou te lembrar a cada {rec.intervalo_dias} dias; o 1º lembrete chega em {data}. "
            "Para não receber mais lembretes, é só responder *parar*.")


def _executar_cancelar_recompra(ctx: Contexto, args: PendenteRecorrencia) -> str:
    recorrencias.definir_ativa(ctx.db, args.recorrencia_id, False, cliente_id=ctx.cliente_id)
    return "Recompra cancelada. Se quiser voltar, é só pedir 🙂"


def _executar_endereco(ctx: Contexto, args: EnderecoEntrada) -> str:
    novo = enderecos.criar_endereco(ctx.db, ctx.cliente_id, args)
    enderecos.definir_padrao(ctx.db, novo.id, ctx.cliente_id)
    return ENDERECO_SALVO


def _executar_pedido_recorrencia(ctx: Contexto, args: PendenteRecorrencia) -> str:
    return _texto_pedido(recorrencias.pedido_da_recorrencia(ctx.db, args.recorrencia_id, ctx.cliente_id, ctx.agora))


ACOES_LOJA = {
    "pedir_produto": (PendentePedido, _executar_pedido),
    "criar_recompra": (PendenteRecompra, _executar_recompra),
    "cancelar_recompra": (PendenteRecorrencia, _executar_cancelar_recompra),
    "cadastrar_endereco": (EnderecoEntrada, _executar_endereco),
    "pedido_recorrencia": (PendenteRecorrencia, _executar_pedido_recorrencia),
}


def executar_acao_loja(pendente: dict, ctx: Contexto) -> str:
    """Grava a acao da loja confirmada pelo tutor. Devolve o texto para o tutor."""
    modelo, funcao = ACOES_LOJA[pendente["acao"]]
    try:
        return funcao(ctx, modelo.model_validate(pendente.get("args")))
    except ValidationError:
        return "Não consegui concluir esse pedido. Vamos tentar de novo?"
    except EstoqueInsuficiente:
        return "Poxa, esse produto acabou agora 😕 Quer que eu veja outra opção?"
    except ErroDeNegocio as erro:
        return f"Não consegui concluir: {erro}"


# ---------- definicoes enviadas ao LLM ----------

def _definicao(nome: str, descricao: str, propriedades: dict, obrigatorios: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": nome, "description": descricao,
        "parameters": {"type": "object", "properties": propriedades, "required": obrigatorios}}}


_PRODUTO = {"type": "string", "description": "Nome do produto como aparece em listar_produtos"}
_ENTREGA = {"type": "string", "enum": ["entrega", "retirada"],
            "description": "entrega no endereço do tutor ou retirada na loja"}
_QTD = {"type": "integer", "minimum": 1, "maximum": 20}

DEFINICOES_LOJA = [
    _definicao("listar_produtos", "Lista os produtos da loja (ração, areia, higiene...) com preço.",
               {"categoria": {"type": "string", "enum": ["racao", "areia", "higiene", "outro"]}}, []),
    _definicao("meu_endereco", "Diz se o tutor já tem endereço de entrega cadastrado.", {}, []),
    _definicao("minhas_recompras", "Lista as recompras automáticas ativas do tutor.", {}, []),
    _definicao("meus_pedidos", "Lista os últimos pedidos da loja do tutor (número, itens, total e status).",
               {}, []),
    _definicao("pedir_produto",
               "Propõe um pedido de produto. Pergunte antes se é entrega ou retirada. "
               "O sistema mostra o resumo e pede a confirmação.",
               {"produto": _PRODUTO, "quantidade": _QTD, "entrega_tipo": _ENTREGA},
               ["produto", "entrega_tipo"]),
    _definicao("criar_recompra",
               "Propõe uma recompra automática: o sistema lembra o tutor a cada X dias e pede o sim "
               "antes de cada pedido. O sistema pede a confirmação.",
               {"produto": _PRODUTO, "quantidade": _QTD,
                "intervalo_dias": {"type": "integer", "minimum": 7, "maximum": 120},
                "entrega_tipo": _ENTREGA, "pet": {"type": "string", "description": "Nome do pet (opcional)"}},
               ["produto", "intervalo_dias", "entrega_tipo"]),
    _definicao("cancelar_recompra", "Propõe cancelar a recompra de um produto. O sistema pede a confirmação.",
               {"produto": _PRODUTO}, ["produto"]),
    _definicao("cadastrar_endereco",
               "Propõe salvar o endereço de entrega do tutor (vira o endereço padrão). "
               "Peça só o CEP, o número e o complemento (se tiver): o sistema completa rua, bairro e "
               "cidade pelo CEP e pede a confirmação. Rua, bairro, cidade e UF só quando o sistema pedir.",
               {"cep": {"type": "string", "description": "8 dígitos, ex.: 01310-930"},
                "numero": {"type": "string"},
                "complemento": {"type": "string", "description": "Apto, bloco... (opcional)"},
                "rua": {"type": "string", "description": "Só se o sistema pedir"},
                "bairro": {"type": "string", "description": "Só se o sistema pedir"},
                "cidade": {"type": "string", "description": "Só se o sistema pedir"},
                "uf": {"type": "string", "description": "Só se o sistema pedir; 2 letras, ex.: SP"}},
               []),
]
