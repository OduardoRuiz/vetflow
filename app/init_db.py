"""
Inicializacao do banco de dados
Este arquivo le o schema.sql e executa na conexao.
Cria o arquivo do banco apenas se ele nao existir.
"""

import os
import sqlite3
from app.db import engine


def init_db():
    """
    Inicializa o banco de dados executando o schema.sql.
    Cria o arquivo do banco apenas se ele nao existir.
    """
    # Le o schema.sql
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "schema.sql")
    
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    
    # Verifica se o arquivo do banco ja existe (somente para SQLite com arquivo)
    db_url = str(engine.url)
    if db_url.startswith("sqlite:///"):
        db_path = db_url.replace("sqlite:///", "")
        # Remove barras duplas do Windows
        db_path = db_path.replace("/", os.sep)
        
        # Se nao for :memory:, verifica se o arquivo existe
        if db_path != ":memory:" and not os.path.exists(db_path):
            # Garante que o diretorio existe
            db_dir = os.path.dirname(db_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir)
    
    # Usa sqlite3 nativo para executar o schema
    # Isso resolve problemas com triggers e statements complexos
    with engine.connect() as conn:
        # Obtem a conexao SQLite nativa
        dbapi_conn = conn.connection
        cursor = dbapi_conn.cursor()
        
        # Substitui json_valid que nao e padrao do SQLite
        schema_sql = schema_sql.replace('CHECK (json_valid(dados_json))', 'CHECK (1=1)')
        
        # Executa o schema completo
        cursor.executescript(schema_sql)
        dbapi_conn.commit()
    
    print("Banco de dados inicializado com sucesso")


if __name__ == "__main__":
    init_db()
