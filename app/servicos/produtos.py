"""
Regras de negocio dos produtos da loja (racao, areia, higiene...).
Sem DELETE: desativar/reativar. O estoque so baixa/volta em servicos/pedidos.py.
"""

from sqlalchemy.orm import Session

from app.erros import ProdutoNaoEncontrado
from app.models import Produtos
from app.schemas import ProdutoAtualizacao, ProdutoEntrada
from app.servicos.nomes import escolher_por_nome

ESTOQUE_BAIXO = 5  # abaixo disso o painel avisa


def criar_produto(db: Session, entrada: ProdutoEntrada) -> Produtos:
    """Cria um produto ativo"""
    produto = Produtos(**entrada.model_dump())
    db.add(produto)
    db.commit()
    return produto


def obter_produto(db: Session, produto_id: int) -> Produtos:
    """Busca o produto pelo id; nao existe -> ProdutoNaoEncontrado"""
    produto = db.query(Produtos).filter(Produtos.id == produto_id).first()
    if produto is None:
        raise ProdutoNaoEncontrado(f"Produto {produto_id} nao encontrado.")
    return produto


def listar_produtos(db: Session, incluir_inativos: bool = False, categoria: str | None = None) -> list[Produtos]:
    """Lista os produtos (so ativos por padrao), por categoria e nome"""
    query = db.query(Produtos)
    if not incluir_inativos:
        query = query.filter(Produtos.ativo == 1)
    if categoria is not None:
        query = query.filter(Produtos.categoria == categoria)
    return query.order_by(Produtos.categoria, Produtos.nome).all()


def nome_com_unidade(produto: Produtos) -> str:
    """'Areia Pipicat Classic' + '4 kg' -> 'Areia Pipicat Classic (4 kg)' (como aparece para o tutor)"""
    return f"{produto.nome} ({produto.unidade})" if produto.unidade else produto.nome


def buscar_produto_por_nome(db: Session, nome: str) -> Produtos:
    """
    Produto ativo pelo nome digitado (regra em servicos/nomes.py); nenhum -> ProdutoNaoEncontrado.
    Aceita tambem o nome com a unidade, copiado da lista (bug real: "Tapete ... (30 un)").
    """
    ativos = listar_produtos(db)
    produto = (escolher_por_nome(ativos, nome, lambda p: p.nome)
               or escolher_por_nome(ativos, nome, nome_com_unidade))
    if produto is None:
        raise ProdutoNaoEncontrado(f"Produto '{nome}' nao encontrado. Consulte listar_produtos.")
    return produto


def atualizar_produto(db: Session, produto_id: int, dados: ProdutoAtualizacao) -> Produtos:
    """Atualiza os campos enviados (inclusive o estoque, num ajuste manual do painel)"""
    produto = obter_produto(db, produto_id)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(produto, campo, valor)
    db.commit()
    return produto


def desativar_produto(db: Session, produto_id: int) -> Produtos:
    """Desativa o produto (ativo=0); nao apagamos nada"""
    produto = obter_produto(db, produto_id)
    produto.ativo = 0
    db.commit()
    return produto


def reativar_produto(db: Session, produto_id: int) -> Produtos:
    """Reativa o produto (ativo=1)"""
    produto = obter_produto(db, produto_id)
    produto.ativo = 1
    db.commit()
    return produto
