"""
Numeros do painel: resumo do topo e relatorio de vendas (so admin).
So consultas; as somas de venda ficam em servicos/pedidos.py.
"""

from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA
from app.models import Agendamentos, Pedidos, Produtos
from app.schemas import RelatorioVendas, ResumoPainel, VendaPorDia, VendaPorProduto
from app.servicos.pedidos import STATUS_ABERTOS, vendas_no_periodo
from app.servicos.produtos import ESTOQUE_BAIXO
from app.servicos.recorrencias import listar_vencidas


def relatorio_vendas(db: Session, inicio: date, fim: date) -> RelatorioVendas:
    """Vendas de inicio a fim (inclusive), sem pedidos cancelados."""
    total, pedidos, por_produto, por_dia = vendas_no_periodo(db, inicio, fim)
    return RelatorioVendas(
        inicio=inicio.strftime(FORMATO_DATA),
        fim=fim.strftime(FORMATO_DATA),
        total_centavos=total,
        pedidos=pedidos,
        ticket_medio_centavos=total // pedidos if pedidos else 0,
        por_produto=[VendaPorProduto(produto_nome=n, quantidade=int(q), total_centavos=int(t)) for n, q, t in por_produto],
        por_dia=[VendaPorDia(dia=d, total_centavos=int(t)) for d, t in por_dia],
    )


def resumo_painel(db: Session, agora: datetime) -> ResumoPainel:
    """Agendamentos validos hoje, pedidos em aberto, recompras vencidas, vendas do mes e estoque baixo."""
    hoje = agora.date().strftime(FORMATO_DATA)
    agendamentos_hoje = (
        db.query(func.count(Agendamentos.id))
        .filter(func.substr(Agendamentos.data_hora_inicio, 1, 10) == hoje,
                Agendamentos.status.in_(("agendado", "confirmado", "concluido")))
        .scalar()
    )
    pedidos_abertos = db.query(func.count(Pedidos.id)).filter(Pedidos.status.in_(STATUS_ABERTOS)).scalar()
    estoque_baixo = (
        db.query(func.count(Produtos.id)).filter(Produtos.ativo == 1, Produtos.estoque < ESTOQUE_BAIXO).scalar()
    )
    vendas_mes, _, _, _ = vendas_no_periodo(db, agora.date().replace(day=1), agora.date())
    return ResumoPainel(
        agendamentos_hoje=agendamentos_hoje,
        pedidos_abertos=pedidos_abertos,
        recorrencias_vencidas=len(listar_vencidas(db, agora)),
        vendas_mes_centavos=vendas_mes,
        produtos_estoque_baixo=estoque_baixo,
    )
