"""
Testes do banco de teste em memoria.
Usam os fixtures do conftest.py: `engine` (schema.sql aplicado em memoria,
com foreign_keys=ON por conexao), `db` (sessao com rollback ao final) e
`dados_basicos` (cliente, pet, servicos, profissionais e expediente).
"""

from sqlalchemy import text

from app.models import (
    Clientes,
    Expediente,
    Pets,
    ProfissionalServicos,
    Profissionais,
    Servicos,
)

TABELAS_ESPERADAS = [
    "configuracoes",
    "usuarios",
    "clientes",
    "enderecos",
    "pets",
    "profissionais",
    "servicos",
    "profissional_servicos",
    "expediente",
    "bloqueios",
    "agendamentos",
    "agenda_slots",
    "produtos",
    "recorrencias",
    "pedidos",
    "itens_pedido",
    "conversas",
    "mensagens_log",
    "avaliacoes",
]


def test_tabelas_existem(engine):
    """Todas as 19 tabelas do schema.sql devem existir no banco de teste"""
    with engine.connect() as conn:
        for tabela in TABELAS_ESPERADAS:
            existe = conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' AND name=:nome"),
                {"nome": tabela},
            ).fetchone()
            assert existe is not None, f"Tabela {tabela} nao encontrada"

        total = conn.execute(
            text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
        ).scalar()
        assert total >= 19, f"Esperava pelo menos 19 tabelas, encontrou {total}"


def test_foreign_keys_ativas_por_conexao(engine):
    """O listener do conftest deve deixar PRAGMA foreign_keys=ON em cada conexao"""
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_dados_basicos(db, dados_basicos):
    """O fixture dados_basicos deve criar cliente, pet, servicos, profissionais e expedientes"""
    assert db.query(Clientes).count() == 1
    assert db.query(Pets).count() == 1
    assert db.query(Servicos).count() == 2
    assert db.query(Profissionais).count() == 2
    assert db.query(ProfissionalServicos).count() == 2
    # 2 profissionais x 5 dias (seg a sex) x 2 turnos (manha e tarde)
    assert db.query(Expediente).count() == 20
    # o pet deve pertencer ao cliente
    assert dados_basicos.pet.cliente_id == dados_basicos.cliente.id


def test_banco_novo_por_teste(db, dados_basicos):
    """Se o fixture engine nao criasse um banco novo por teste, este teste veria dados duplicados"""
    assert db.query(Clientes).count() == 1
    assert db.query(Expediente).count() == 20
