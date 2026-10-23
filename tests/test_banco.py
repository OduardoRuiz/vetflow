"""
Teste que verifica se as 19 tabelas existem no banco em memoria
"""

import pytest
import os
from sqlalchemy import create_engine, text


def test_tabelas_existem():
    """Testa se todas as 19 tabelas do schema.sql existem"""
    # Cria engine em memoria
    engine = create_engine("sqlite:///:memory:")
    
    # Le o schema.sql
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "schema.sql")
    
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    
    # Substitui json_valid que nao e padrao do SQLite
    schema_sql = schema_sql.replace('CHECK (json_valid(dados_json))', 'CHECK (1=1)')
    
    # Executa o schema usando sqlite3 nativo
    with engine.connect() as conn:
        dbapi_conn = conn.connection
        cursor = dbapi_conn.cursor()
        cursor.executescript(schema_sql)
        dbapi_conn.commit()
    
    # Lista de todas as tabelas que devem existir
    tabelas_esperadas = [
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
    
    # Verifica cada tabela
    with engine.connect() as conn:
        for tabela in tabelas_esperadas:
            # Testa se a tabela existe
            result = conn.execute(
                text(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{tabela}'")
            )
            assert result.fetchone() is not None, f"Tabela {tabela} nao encontrada"
    
    # Conta o total de tabelas criadas
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
        )
        total_tabelas = result.scalar()
        assert total_tabelas >= 19, f"Esperava pelo menos 19 tabelas, Encontrou {total_tabelas}"
