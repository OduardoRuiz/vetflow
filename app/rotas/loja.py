"""
Rotas do painel para a loja: produtos, pedidos, recompras, relatorio de
vendas e o resumo do topo. So o papel admin acessa (como o resto do painel).
Sem regra de negocio aqui: cada rota chama um servico; erros de negocio viram
status HTTP pelo handler global (main.py / erros_http.py).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import relogio
from app.db import get_db
from app.dependencias import exigir_papel
from app.models import Usuarios
from app.schemas import (
    CategoriaProduto,
    MudarStatusPedidoEntrada,
    PedidoDetalhe,
    PedidoEntrada,
    ProdutoAtualizacao,
    ProdutoEntrada,
    ProdutoSaida,
    RecorrenciaDetalhe,
    RelatorioAgendamentos,
    RelatorioVendas,
    ResultadoLembretes,
    ResumoPainel,
    StatusAgendamento,
    StatusPedido,
)
from app.servicos import pedidos as servico_pedidos
from app.servicos import produtos as servico_produtos
from app.servicos import recorrencias as servico_recorrencias
from app.servicos import relatorios as servico_relatorios
from app.whatsapp import lembretes

router = APIRouter(tags=["loja"])

Admin = Annotated[Usuarios, Depends(exigir_papel("admin"))]


# ---------------- produtos ----------------

@router.post("/produtos", response_model=ProdutoSaida, status_code=201)
def rota_criar_produto(entrada: ProdutoEntrada, db: Session = Depends(get_db), admin: Admin = None):
    return servico_produtos.criar_produto(db, entrada)


@router.get("/produtos", response_model=list[ProdutoSaida])
def rota_listar_produtos(
    incluir_inativos: bool = False,
    categoria: CategoriaProduto | None = None,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_produtos.listar_produtos(db, incluir_inativos=incluir_inativos, categoria=categoria)


@router.patch("/produtos/{produto_id}", response_model=ProdutoSaida)
def rota_atualizar_produto(produto_id: int, dados: ProdutoAtualizacao, db: Session = Depends(get_db),
                           admin: Admin = None):
    return servico_produtos.atualizar_produto(db, produto_id, dados)


@router.post("/produtos/{produto_id}/desativar", response_model=ProdutoSaida)
def rota_desativar_produto(produto_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_produtos.desativar_produto(db, produto_id)


@router.post("/produtos/{produto_id}/reativar", response_model=ProdutoSaida)
def rota_reativar_produto(produto_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_produtos.reativar_produto(db, produto_id)


# ---------------- pedidos ----------------

@router.post("/pedidos", response_model=PedidoDetalhe, status_code=201)
def rota_criar_pedido(entrada: PedidoEntrada, db: Session = Depends(get_db), admin: Admin = None):
    return servico_pedidos.criar_pedido(
        db, entrada.cliente_id, entrada.itens, entrada.entrega_tipo, entrada.endereco_id,
        "painel", relogio.agora_local(), observacoes=entrada.observacoes,
    )


@router.get("/pedidos", response_model=list[PedidoDetalhe])
def rota_listar_pedidos(
    status: StatusPedido | None = None,
    abertos: bool = False,
    limite: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    return servico_pedidos.listar_pedidos(db, status=status, abertos=abertos, limite=limite)


@router.post("/pedidos/{pedido_id}/status", response_model=PedidoDetalhe)
def rota_status_pedido(pedido_id: int, entrada: MudarStatusPedidoEntrada, db: Session = Depends(get_db),
                       admin: Admin = None):
    return servico_pedidos.atualizar_status_pedido(db, pedido_id, entrada.status, relogio.agora_local())


@router.post("/pedidos/{pedido_id}/cancelar", response_model=PedidoDetalhe)
def rota_cancelar_pedido(pedido_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_pedidos.cancelar_pedido(db, pedido_id, relogio.agora_local())


# ---------------- recompras ----------------

@router.get("/recorrencias", response_model=list[RecorrenciaDetalhe])
def rota_listar_recorrencias(so_ativas: bool = True, db: Session = Depends(get_db), admin: Admin = None):
    return servico_recorrencias.listar_recorrencias(db, so_ativas=so_ativas)


@router.get("/recorrencias/previsao", response_model=list[RecorrenciaDetalhe])
def rota_previsao_lembretes(data: date, db: Session = Depends(get_db), admin: Admin = None):
    """Quais lembretes a rotina das 12h vai mandar em `data` (AAAA-MM-DD). So leitura."""
    return servico_recorrencias.lembretes_previstos(db, data, relogio.agora_local())


@router.post("/recorrencias/{recorrencia_id}/pausar", response_model=RecorrenciaDetalhe)
def rota_pausar_recorrencia(recorrencia_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_recorrencias.definir_ativa(db, recorrencia_id, False)


@router.post("/recorrencias/{recorrencia_id}/reativar", response_model=RecorrenciaDetalhe)
def rota_reativar_recorrencia(recorrencia_id: int, db: Session = Depends(get_db), admin: Admin = None):
    return servico_recorrencias.definir_ativa(db, recorrencia_id, True)


@router.post("/recorrencias/{recorrencia_id}/antecipar", response_model=RecorrenciaDetalhe)
def rota_antecipar_recorrencia(recorrencia_id: int, db: Session = Depends(get_db), admin: Admin = None):
    """Demonstracao: faz a recompra vencer hoje (o lembrete sai na proxima rodada)."""
    return servico_recorrencias.antecipar_para_hoje(db, recorrencia_id, relogio.agora_local())


@router.post("/recorrencias/rodar", response_model=ResultadoLembretes)
def rota_rodar_recorrencias(db: Session = Depends(get_db), admin: Admin = None):
    """Roda AGORA a mesma rotina das 12h (para testes e para a apresentacao)."""
    return lembretes.rodar_lembretes(db, relogio.agora_local())


# ---------------- relatorios ----------------

@router.get("/relatorios/resumo", response_model=ResumoPainel)
def rota_resumo(db: Session = Depends(get_db), admin: Admin = None):
    return servico_relatorios.resumo_painel(db, relogio.agora_local())


@router.get("/relatorios/vendas", response_model=RelatorioVendas)
def rota_vendas(inicio: date, fim: date, db: Session = Depends(get_db), admin: Admin = None):
    if fim < inicio:
        raise HTTPException(status_code=422, detail="O fim do periodo precisa ser depois do inicio.")
    return servico_relatorios.relatorio_vendas(db, inicio, fim)


@router.get("/relatorios/agendamentos", response_model=RelatorioAgendamentos)
def rota_relatorio_agendamentos(
    inicio: date,
    fim: date,
    status: StatusAgendamento | None = None,
    servico_id: int | None = None,
    db: Session = Depends(get_db),
    admin: Admin = None,
):
    if fim < inicio:
        raise HTTPException(status_code=422, detail="O fim do periodo precisa ser depois do inicio.")
    return servico_relatorios.relatorio_agendamentos(db, inicio, fim, status, servico_id)
