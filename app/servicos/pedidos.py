"""
Regras de negocio dos pedidos da loja.

criar_pedido grava o pedido, os itens (com o preco do momento) e da BAIXA no
estoque na MESMA transacao. A baixa e um UPDATE atomico
"estoque = estoque - q WHERE estoque >= q": se dois pedidos disputam a
ultima unidade, so um consegue (o CHECK estoque >= 0 do banco e a garantia
final). Cancelar devolve o estoque, tambem na mesma transacao.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA_HORA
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
from app.models import Clientes, Enderecos, ItensPedido, Pedidos, Produtos
from app.schemas import ItemPedidoEntrada, ItemPedidoSaida, PedidoDetalhe

# Caminho do pedido; cancelar so pelo cancelar_pedido
TRANSICOES_PEDIDO: dict[str, set[str]] = {
    "pendente": {"confirmado"},
    "confirmado": {"separando"},
    "separando": {"pronto"},
    "pronto": {"entregue"},
}
STATUS_ABERTOS = ("pendente", "confirmado", "separando", "pronto")


def texto_endereco(endereco: Enderecos | None) -> str | None:
    """'Rua X, 10 - Centro, Sao Paulo/SP' (so para o painel e o resumo ao tutor)"""
    if endereco is None:
        return None
    bairro = f" - {endereco.bairro}" if endereco.bairro else ""
    return f"{endereco.rua}, {endereco.numero}{bairro}, {endereco.cidade}/{endereco.uf}"


def validar_entrega(db: Session, cliente_id: int, entrega_tipo: str, endereco_id: int | None) -> int | None:
    """Retirada nao usa endereco; entrega exige um endereco DO cliente."""
    if entrega_tipo == "retirada":
        return None
    if endereco_id is None:
        raise EnderecoObrigatorio()
    endereco = db.query(Enderecos).filter(Enderecos.id == endereco_id, Enderecos.cliente_id == cliente_id).first()
    if endereco is None:
        raise EnderecoNaoEncontrado()
    return endereco.id


def criar_pedido(
    db: Session,
    cliente_id: int,
    itens: list[ItemPedidoEntrada],
    entrega_tipo: str,
    endereco_id: int | None,
    origem: str,
    agora: datetime,
    recorrencia_id: int | None = None,
    observacoes: str | None = None,
) -> PedidoDetalhe:
    """Cria o pedido com itens e baixa de estoque numa unica transacao."""
    cliente = db.query(Clientes).filter(Clientes.id == cliente_id).first()
    if cliente is None or cliente.ativo != 1:
        raise ClienteNaoEncontrado(f"Cliente {cliente_id} nao encontrado ou inativo.")
    if not itens:
        raise PedidoInvalido("O pedido precisa de pelo menos 1 item.")
    if len({i.produto_id for i in itens}) != len(itens):
        raise PedidoInvalido("Cada produto deve aparecer uma vez so (some as quantidades).")
    endereco_id = validar_entrega(db, cliente_id, entrega_tipo, endereco_id)

    agora_txt = agora.strftime(FORMATO_DATA_HORA)
    pedido = Pedidos(cliente_id=cliente_id, recorrencia_id=recorrencia_id, entrega_tipo=entrega_tipo,
                     endereco_id=endereco_id, status="pendente", origem=origem, total_centavos=0,
                     observacoes=observacoes, criado_em=agora_txt, atualizado_em=agora_txt)
    db.add(pedido)
    try:
        db.flush()
        total = 0
        for item in itens:
            produto = db.query(Produtos).filter(Produtos.id == item.produto_id).first()
            if produto is None or produto.ativo != 1:
                raise ProdutoNaoEncontrado(f"Produto {item.produto_id} nao encontrado ou inativo.")
            baixa = db.execute(
                update(Produtos)
                .where(Produtos.id == produto.id, Produtos.estoque >= item.quantidade)
                .values(estoque=Produtos.estoque - item.quantidade)
            )
            if baixa.rowcount != 1:
                raise EstoqueInsuficiente(f"Estoque insuficiente de {produto.nome}.")
            db.add(ItensPedido(pedido_id=pedido.id, produto_id=produto.id, quantidade=item.quantidade,
                               preco_unit_centavos=produto.preco_centavos))
            total += produto.preco_centavos * item.quantidade
        pedido.total_centavos = total
        db.commit()
    except (EstoqueInsuficiente, ProdutoNaoEncontrado):
        db.rollback()
        raise
    except IntegrityError:
        # Garantia final: o CHECK (estoque >= 0) ou uma FK barrou no banco
        db.rollback()
        raise EstoqueInsuficiente()
    return obter_pedido_detalhe(db, pedido.id)


def _obter_pedido(db: Session, pedido_id: int, cliente_id: int | None = None) -> Pedidos:
    """Pedido pelo id; se cliente_id vier, precisa ser dele (senao 'nao encontrado')"""
    pedido = db.query(Pedidos).filter(Pedidos.id == pedido_id).first()
    if pedido is None or (cliente_id is not None and pedido.cliente_id != cliente_id):
        raise PedidoNaoEncontrado()
    return pedido


def cancelar_pedido(db: Session, pedido_id: int, agora: datetime, cliente_id: int | None = None) -> PedidoDetalhe:
    """Cancela o pedido e DEVOLVE o estoque de cada item, na mesma transacao."""
    pedido = _obter_pedido(db, pedido_id, cliente_id)
    if pedido.status == "cancelado":
        raise PedidoJaCancelado()
    if pedido.status == "entregue":
        raise PedidoNaoCancelavel()
    for item in db.query(ItensPedido).filter(ItensPedido.pedido_id == pedido.id).all():
        db.execute(update(Produtos).where(Produtos.id == item.produto_id)
                   .values(estoque=Produtos.estoque + item.quantidade))
    pedido.status = "cancelado"
    pedido.atualizado_em = agora.strftime(FORMATO_DATA_HORA)
    db.commit()
    return obter_pedido_detalhe(db, pedido.id)


def atualizar_status_pedido(db: Session, pedido_id: int, novo_status: str, agora: datetime) -> PedidoDetalhe:
    """Avanca o pedido um passo (pendente->confirmado->separando->pronto->entregue)."""
    pedido = _obter_pedido(db, pedido_id)
    if pedido.status == "cancelado":
        raise PedidoJaCancelado()
    if novo_status not in TRANSICOES_PEDIDO.get(pedido.status, set()):
        raise TransicaoInvalida(f"Nao e possivel ir de '{pedido.status}' para '{novo_status}'.")
    pedido.status = novo_status
    pedido.atualizado_em = agora.strftime(FORMATO_DATA_HORA)
    db.commit()
    return obter_pedido_detalhe(db, pedido.id)


def _para_detalhe(db: Session, pedido: Pedidos) -> PedidoDetalhe:
    cliente_nome = db.query(Clientes.nome).filter(Clientes.id == pedido.cliente_id).scalar()
    endereco = db.query(Enderecos).filter(Enderecos.id == pedido.endereco_id).first() if pedido.endereco_id else None
    itens = (
        db.query(ItensPedido, Produtos.nome)
        .join(Produtos, ItensPedido.produto_id == Produtos.id)
        .filter(ItensPedido.pedido_id == pedido.id)
        .order_by(ItensPedido.id)
        .all()
    )
    return PedidoDetalhe(
        id=pedido.id, cliente_id=pedido.cliente_id, cliente_nome=cliente_nome,
        recorrencia_id=pedido.recorrencia_id, entrega_tipo=pedido.entrega_tipo,
        endereco=texto_endereco(endereco), status=pedido.status, origem=pedido.origem,
        total_centavos=pedido.total_centavos, observacoes=pedido.observacoes,
        criado_em=pedido.criado_em, atualizado_em=pedido.atualizado_em,
        itens=[ItemPedidoSaida(produto_id=i.produto_id, produto_nome=nome, quantidade=i.quantidade,
                               preco_unit_centavos=i.preco_unit_centavos) for i, nome in itens],
    )


def obter_pedido_detalhe(db: Session, pedido_id: int) -> PedidoDetalhe:
    """Pedido com nomes e itens; inexistente -> PedidoNaoEncontrado"""
    return _para_detalhe(db, _obter_pedido(db, pedido_id))


def listar_pedidos(
    db: Session,
    status: str | None = None,
    abertos: bool = False,
    cliente_id: int | None = None,
    limite: int = 100,
) -> list[PedidoDetalhe]:
    """Pedidos do mais novo para o mais antigo. abertos=True: so os que ainda nao terminaram."""
    query = db.query(Pedidos)
    if status is not None:
        query = query.filter(Pedidos.status == status)
    if abertos:
        query = query.filter(Pedidos.status.in_(STATUS_ABERTOS))
    if cliente_id is not None:
        query = query.filter(Pedidos.cliente_id == cliente_id)
    pedidos = query.order_by(Pedidos.id.desc()).limit(max(1, min(limite, 100))).all()
    return [_para_detalhe(db, p) for p in pedidos]


def vendas_no_periodo(db: Session, inicio: date, fim: date) -> tuple[int, int, list, list]:
    """
    Soma das vendas de inicio a fim (inclusive), sem cancelados.
    Devolve (total_centavos, n_pedidos, [(produto, qtd, total)], [(dia, total)]).
    """
    de = datetime.combine(inicio, time.min).strftime(FORMATO_DATA_HORA)
    ate = datetime.combine(fim + timedelta(days=1), time.min).strftime(FORMATO_DATA_HORA)
    validos = (Pedidos.status != "cancelado", Pedidos.criado_em >= de, Pedidos.criado_em < ate)

    total, quantidade = db.query(func.coalesce(func.sum(Pedidos.total_centavos), 0), func.count(Pedidos.id)) \
        .filter(*validos).one()
    por_produto = (
        db.query(Produtos.nome, func.sum(ItensPedido.quantidade),
                 func.sum(ItensPedido.quantidade * ItensPedido.preco_unit_centavos))
        .join(ItensPedido, ItensPedido.produto_id == Produtos.id)
        .join(Pedidos, Pedidos.id == ItensPedido.pedido_id)
        .filter(*validos)
        .group_by(Produtos.id)
        .order_by(func.sum(ItensPedido.quantidade * ItensPedido.preco_unit_centavos).desc())
        .all()
    )
    dia = func.substr(Pedidos.criado_em, 1, 10)
    por_dia = db.query(dia, func.sum(Pedidos.total_centavos)).filter(*validos).group_by(dia).order_by(dia).all()
    return int(total), int(quantidade), [tuple(l) for l in por_produto], [tuple(l) for l in por_dia]
