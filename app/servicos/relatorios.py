"""
Numeros do painel: resumo do topo e relatorios de vendas e de agendamentos (so admin).
So consultas; as somas de venda ficam em servicos/pedidos.py.
"""

from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constantes import FORMATO_DATA
from app.models import Agendamentos, Pedidos, Produtos, Servicos
from app.schemas import (
    AgendamentosPorDia,
    AgendamentosPorDiaSemana,
    AgendamentosPorHora,
    AgendamentosPorServico,
    AgendamentosPorStatus,
    RelatorioAgendamentos,
    RelatorioVendas,
    ResumoPainel,
    VendaPorDia,
    VendaPorProduto,
)
from app.servicos.conversas import listar_aguardando_atendente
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


STATUS_AGENDAMENTO = ("agendado", "confirmado", "concluido", "cancelado", "faltou")


def relatorio_agendamentos(
    db: Session, inicio: date, fim: date, status: str | None = None, servico_id: int | None = None
) -> RelatorioAgendamentos:
    """Agendamentos de inicio a fim (inclusive), pelo dia do horario marcado; filtra por status e servico."""
    dia = func.substr(Agendamentos.data_hora_inicio, 1, 10)
    base = [dia >= inicio.strftime(FORMATO_DATA), dia <= fim.strftime(FORMATO_DATA)]
    if status:
        base.append(Agendamentos.status == status)
    if servico_id:
        base.append(Agendamentos.servico_id == servico_id)

    contagem_status = dict(
        db.query(Agendamentos.status, func.count(Agendamentos.id)).filter(*base).group_by(Agendamentos.status).all()
    )
    por_servico = (
        db.query(Servicos.nome, func.count(Agendamentos.id))
        .join(Servicos, Servicos.id == Agendamentos.servico_id)
        .filter(*base)
        .group_by(Servicos.id)
        .order_by(func.count(Agendamentos.id).desc(), Servicos.nome)
        .all()
    )
    por_dia = db.query(dia, func.count(Agendamentos.id)).filter(*base).group_by(dia).order_by(dia).all()
    # %w do SQLite: 0 = domingo; aqui 0 = segunda
    semana = dict(
        db.query(func.strftime("%w", dia), func.count(Agendamentos.id)).filter(*base).group_by(func.strftime("%w", dia)).all()
    )
    hora = func.substr(Agendamentos.data_hora_inicio, 12, 2)
    por_hora = db.query(hora, func.count(Agendamentos.id)).filter(*base).group_by(hora).order_by(hora).all()
    return RelatorioAgendamentos(
        inicio=inicio.strftime(FORMATO_DATA),
        fim=fim.strftime(FORMATO_DATA),
        total=sum(contagem_status.values()),
        por_status=[AgendamentosPorStatus(status=s, quantidade=contagem_status.get(s, 0)) for s in STATUS_AGENDAMENTO],
        por_servico=[AgendamentosPorServico(servico_nome=n, quantidade=int(q)) for n, q in por_servico],
        por_dia=[AgendamentosPorDia(dia=d, quantidade=int(q)) for d, q in por_dia],
        por_dia_semana=[AgendamentosPorDiaSemana(dia_semana=i, quantidade=int(semana.get(str((i + 1) % 7), 0)))
                        for i in range(7)],
        por_hora=[AgendamentosPorHora(hora=int(h), quantidade=int(q)) for h, q in por_hora],
    )


def resumo_painel(db: Session, agora: datetime) -> ResumoPainel:
    """Agendamentos validos hoje, pedidos em aberto, recompras vencidas, vendas do mes, estoque baixo e
    conversas esperando atendente."""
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
        atendimentos_aguardando=len(listar_aguardando_atendente(db, agora)),
    )
