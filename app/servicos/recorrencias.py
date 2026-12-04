"""
Regras de negocio da recompra recorrente (tabela recorrencias).

A rotina diaria (whatsapp/lembretes.py) pede as recorrencias VENCIDAS
(proxima_data <= hoje) so de clientes que aceitam lembretes, manda o lembrete
e AVANCA a proxima_data na hora: assim o mesmo lembrete nunca sai duas vezes.
O pedido so nasce quando o tutor responde "sim" (pedido_da_recorrencia).
"""

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA
from app.erros import ClienteNaoEncontrado, PetNaoEncontrado, ProdutoNaoEncontrado, RecorrenciaNaoEncontrada
from app.models import Clientes, Pets, Produtos, Recorrencias
from app.schemas import ItemPedidoEntrada, PedidoDetalhe, RecorrenciaDetalhe
from app.servicos.pedidos import validar_entrega, criar_pedido


def criar_recorrencia(
    db: Session,
    cliente_id: int,
    produto_id: int,
    quantidade: int,
    intervalo_dias: int,
    entrega_tipo: str,
    endereco_id: int | None,
    agora: datetime,
    pet_id: int | None = None,
    primeira_data: date | None = None,
) -> RecorrenciaDetalhe:
    """Cria a recompra; o 1o lembrete sai em `primeira_data` (padrao: hoje + intervalo)."""
    cliente = db.query(Clientes).filter(Clientes.id == cliente_id).first()
    if cliente is None or cliente.ativo != 1:
        raise ClienteNaoEncontrado(f"Cliente {cliente_id} nao encontrado ou inativo.")
    produto = db.query(Produtos).filter(Produtos.id == produto_id).first()
    if produto is None or produto.ativo != 1:
        raise ProdutoNaoEncontrado(f"Produto {produto_id} nao encontrado ou inativo.")
    if pet_id is not None and db.query(Pets).filter(Pets.id == pet_id, Pets.cliente_id == cliente_id).first() is None:
        raise PetNaoEncontrado()
    endereco_id = validar_entrega(db, cliente_id, entrega_tipo, endereco_id)
    proxima = primeira_data or (agora.date() + timedelta(days=intervalo_dias))
    recorrencia = Recorrencias(cliente_id=cliente_id, pet_id=pet_id, produto_id=produto_id, quantidade=quantidade,
                               intervalo_dias=intervalo_dias, proxima_data=proxima.strftime(FORMATO_DATA),
                               entrega_tipo=entrega_tipo, endereco_id=endereco_id, ativa=1)
    db.add(recorrencia)
    db.commit()
    return obter_recorrencia_detalhe(db, recorrencia.id)


def _obter(db: Session, recorrencia_id: int, cliente_id: int | None = None) -> Recorrencias:
    rec = db.query(Recorrencias).filter(Recorrencias.id == recorrencia_id).first()
    if rec is None or (cliente_id is not None and rec.cliente_id != cliente_id):
        raise RecorrenciaNaoEncontrada()
    return rec


def _para_detalhe(db: Session, rec: Recorrencias) -> RecorrenciaDetalhe:
    cliente_nome = db.query(Clientes.nome).filter(Clientes.id == rec.cliente_id).scalar()
    produto = db.query(Produtos).filter(Produtos.id == rec.produto_id).one()
    pet_nome = db.query(Pets.nome).filter(Pets.id == rec.pet_id).scalar() if rec.pet_id else None
    return RecorrenciaDetalhe(
        id=rec.id, cliente_id=rec.cliente_id, cliente_nome=cliente_nome, pet_nome=pet_nome,
        produto_id=produto.id, produto_nome=produto.nome, produto_unidade=produto.unidade,
        preco_unit_centavos=produto.preco_centavos, quantidade=rec.quantidade,
        intervalo_dias=rec.intervalo_dias, proxima_data=rec.proxima_data, entrega_tipo=rec.entrega_tipo,
        endereco_id=rec.endereco_id, ativa=bool(rec.ativa),
    )


def obter_recorrencia_detalhe(db: Session, recorrencia_id: int, cliente_id: int | None = None) -> RecorrenciaDetalhe:
    """Recompra com nomes; inexistente (ou de outro cliente) -> RecorrenciaNaoEncontrada"""
    return _para_detalhe(db, _obter(db, recorrencia_id, cliente_id))


def listar_recorrencias(db: Session, cliente_id: int | None = None, so_ativas: bool = True) -> list[RecorrenciaDetalhe]:
    """Recompras pela data do proximo lembrete."""
    query = db.query(Recorrencias)
    if cliente_id is not None:
        query = query.filter(Recorrencias.cliente_id == cliente_id)
    if so_ativas:
        query = query.filter(Recorrencias.ativa == 1)
    return [_para_detalhe(db, r) for r in query.order_by(Recorrencias.proxima_data, Recorrencias.id).all()]


def definir_ativa(db: Session, recorrencia_id: int, ativa: bool, cliente_id: int | None = None) -> RecorrenciaDetalhe:
    """Pausa/cancela (ativa=False) ou reativa a recompra; nao apagamos nada."""
    rec = _obter(db, recorrencia_id, cliente_id)
    rec.ativa = 1 if ativa else 0
    db.commit()
    return _para_detalhe(db, rec)


def _que_podem_lembrar(db: Session):
    """Consulta base da rotina: ativa, de cliente ativo que ACEITA lembretes e de produto ativo."""
    return (
        db.query(Recorrencias)
        .join(Clientes, Clientes.id == Recorrencias.cliente_id)
        .join(Produtos, Produtos.id == Recorrencias.produto_id)
        .filter(Recorrencias.ativa == 1, Clientes.ativo == 1, Clientes.aceita_lembretes == 1, Produtos.ativo == 1)
    )


def listar_vencidas(db: Session, agora: datetime) -> list[RecorrenciaDetalhe]:
    """Ativas com proxima_data <= hoje, de clientes ativos que ACEITAM lembretes e produto ativo."""
    hoje = agora.date().strftime(FORMATO_DATA)
    linhas = (
        _que_podem_lembrar(db)
        .filter(Recorrencias.proxima_data <= hoje)
        .order_by(Recorrencias.proxima_data, Recorrencias.id)
        .all()
    )
    return [_para_detalhe(db, r) for r in linhas]


def lembretes_previstos(db: Session, data_alvo: date, agora: datetime) -> list[RecorrenciaDetalhe]:
    """Recompras que a rotina das 12h vai lembrar em `data_alvo` (so leitura, nao envia nem grava).

    Usa a mesma regra de quem pode receber que listar_vencidas. O 1o lembrete sai em
    max(proxima_data, hoje); depois a rotina avanca para (dia do envio + intervalo), entao os
    seguintes saem a cada `intervalo_dias`. Simplificacao: supoe que a rotina de hoje ainda vai
    rodar e que nada atrasa (conversa ocupada, WhatsApp fora do ar). Data passada: lista vazia.
    """
    hoje = agora.date()
    if data_alvo < hoje:
        return []
    previstas = []
    for rec in _que_podem_lembrar(db).order_by(Recorrencias.proxima_data, Recorrencias.id).all():
        primeiro = max(datetime.strptime(rec.proxima_data, FORMATO_DATA).date(), hoje)
        dias = (data_alvo - primeiro).days
        if dias >= 0 and dias % rec.intervalo_dias == 0:
            previstas.append(_para_detalhe(db, rec))
    return previstas


def avancar_recorrencia(db: Session, recorrencia_id: int, agora: datetime) -> RecorrenciaDetalhe:
    """Lembrete enviado: proxima_data = hoje + intervalo (nunca manda o mesmo de novo)."""
    rec = _obter(db, recorrencia_id)
    rec.proxima_data = (agora.date() + timedelta(days=rec.intervalo_dias)).strftime(FORMATO_DATA)
    db.commit()
    return _para_detalhe(db, rec)


def antecipar_para_hoje(db: Session, recorrencia_id: int, agora: datetime) -> RecorrenciaDetalhe:
    """Painel/demonstracao: faz a recompra vencer hoje (a rotina pega na proxima rodada)."""
    rec = _obter(db, recorrencia_id)
    rec.proxima_data = agora.date().strftime(FORMATO_DATA)
    db.commit()
    return _para_detalhe(db, rec)


def pedido_da_recorrencia(db: Session, recorrencia_id: int, cliente_id: int, agora: datetime) -> PedidoDetalhe:
    """Tutor disse "sim" ao lembrete: cria o pedido com origem 'recorrencia'."""
    rec = _obter(db, recorrencia_id, cliente_id)
    if rec.ativa != 1:
        raise RecorrenciaNaoEncontrada("Essa recompra nao esta mais ativa.")
    return criar_pedido(
        db, cliente_id, [ItemPedidoEntrada(produto_id=rec.produto_id, quantidade=rec.quantidade)],
        rec.entrega_tipo, rec.endereco_id, "recorrencia", agora, recorrencia_id=rec.id,
    )
