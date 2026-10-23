"""
Teste que compara os modelos do SQLAlchemy com o schema do banco.
Para cada tabela mapeada em models.py, compara os nomes das colunas
com o resultado de PRAGMA table_info(tabela).
"""

import os
from sqlalchemy import create_engine, text
from app.models import Base


def test_models_vs_schema():
    """
    Testa se os modelos refletem exatamente o schema.sql.
    Compara colunas do model com PRAGMA table_info para cada tabela.
    """
    # Cria engine em memoria
    engine = create_engine("sqlite:///:memory:")
    
    # Le o schema.sql
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "schema.sql")
    
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    
    # Substitui json_valid que nao e padrao do SQLite
    schema_sql = schema_sql.replace('CHECK (json_valid(dados_json))', 'CHECK (1=1)')
    
    # Executa o schema
    with engine.connect() as conn:
        dbapi_conn = conn.connection
        cursor = dbapi_conn.cursor()
        cursor.executescript(schema_sql)
        dbapi_conn.commit()
    
    # Obtem todas as tabelas dos modelos
    models = []
    for table in Base.metadata.tables.values():
        models.append((table.name, table))
    
    # Ordena por nome da tabela
    models.sort(key=lambda x: x[0])
    
    # Para cada modelo, compara com o PRAGMA
    divergencias = []
    
    for table_name, table in models:
        # Obtem colunas do model
        model_columns = set()
        for column in table.columns:
            model_columns.add(column.name)
        
        # Obtem colunas do banco com PRAGMA
        with engine.connect() as conn:
            result = conn.execute(text(f"PRAGMA table_info({table_name})"))
            db_columns = set()
            for row in result:
                db_columns.add(row[1])  # nome da coluna está no índice 1
        
        # Compara
        if model_columns != db_columns:
            so_no_model = sorted(model_columns - db_columns)
            so_no_banco = sorted(db_columns - model_columns)
            divergencias.append({
                'tabela': table_name,
                'so_no_model': so_no_model,
                'so_no_banco': so_no_banco,
            })
    
    # Se houver divergências, falha o teste
    if divergencias:
        msg = "\nDivergências entre models.py e schema.sql:\n"
        for div in divergencias:
            msg += f"\nTabela: {div['tabela']}\n"
            if div['so_no_model']:
                msg += f"  Só no model: {div['so_no_model']}\n"
            if div['so_no_banco']:
                msg += f"  Só no banco: {div['so_no_banco']}\n"
        raise AssertionError(msg)
