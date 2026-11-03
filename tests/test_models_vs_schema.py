"""
Testes que comparam os modelos do SQLAlchemy (app/models.py) com o schema.sql.

Usam o fixture `engine` do conftest.py, que cria o banco em memoria aplicando
o schema.sql. Para cada tabela mapeada em models.py, conferem:
  - os nomes das colunas (PRAGMA table_info);
  - a chave primaria (campo "pk" do PRAGMA table_info);
  - as constraints UNIQUE (PRAGMA index_list + index_info, origin='u').
Qualquer divergencia entre model e schema faz o teste falhar.
"""

from sqlalchemy import UniqueConstraint, text
from app.models import Base


def _linhas(conn, sql):
    """Executa um PRAGMA e devolve as linhas como dicionarios"""
    return conn.execute(text(sql)).mappings().all()


def test_colunas_iguais(engine):
    """Cada tabela do model deve ter exatamente as mesmas colunas do schema.sql"""
    with engine.connect() as conn:
        for nome, table in sorted(Base.metadata.tables.items()):
            colunas_model = {c.name for c in table.columns}
            colunas_banco = {r["name"] for r in _linhas(conn, f"PRAGMA table_info({nome})")}
            assert colunas_model == colunas_banco, (
                f"Tabela {nome}: so no model {sorted(colunas_model - colunas_banco)}, "
                f"so no banco {sorted(colunas_banco - colunas_model)}"
            )


def test_chaves_primarias_iguais(engine):
    """A chave primaria do model deve ser a mesma do schema (campo pk > 0 no table_info)"""
    with engine.connect() as conn:
        for nome, table in sorted(Base.metadata.tables.items()):
            pk_banco = {r["name"] for r in _linhas(conn, f"PRAGMA table_info({nome})") if r["pk"] > 0}
            pk_model = {c.name for c in table.primary_key.columns}
            assert pk_banco == pk_model, (
                f"Tabela {nome}: PK no banco {sorted(pk_banco)}, no model {sorted(pk_model)}"
            )


def test_uniques_iguais(engine):
    """
    Toda constraint UNIQUE do schema (indice unico com origin='u' no index_list)
    deve existir no model e vice-versa. No model, UNIQUE pode ser um
    UniqueConstraint ou uma coluna com unique=True.
    """
    with engine.connect() as conn:
        for nome, table in sorted(Base.metadata.tables.items()):
            uniques_banco = set()
            for idx in _linhas(conn, f"PRAGMA index_list({nome})"):
                if idx["unique"] and idx["origin"] == "u":
                    colunas = frozenset(
                        r["name"] for r in _linhas(conn, f"PRAGMA index_info({idx['name']})")
                    )
                    uniques_banco.add(colunas)

            uniques_model = set()
            for constraint in table.constraints:
                if isinstance(constraint, UniqueConstraint):
                    uniques_model.add(frozenset(c.name for c in constraint.columns))
            for col in table.columns:
                if col.unique:
                    uniques_model.add(frozenset([col.name]))

            assert uniques_banco == uniques_model, (
                f"Tabela {nome}: UNIQUE no banco {[sorted(u) for u in uniques_banco]}, "
                f"no model {[sorted(u) for u in uniques_model]}"
            )
