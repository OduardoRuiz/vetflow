"""
Conexao com o banco de dados SQLite
Este arquivo configura o engine, a sessao e a dependencia get_db do SQLAlchemy.
"""

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import config

# Cria o engine com configuracoes especificas para SQLite
# foreign_keys=ON: ativa o suporte a chaves estrangeiras
# journal_mode=WAL: melhora o desempenho em leitura/escrita
engine = create_engine(
    config.database_url,
    connect_args={
        "check_same_thread": False,
        # Espera ate 15 s por um lock em vez de falhar na hora com "database is
        # locked" (webhook em segundo plano e painel gravando ao mesmo tempo).
        # E o busy_timeout do sqlite3 do Python (o padrao seria 5 s).
        "timeout": 15,
    },
)

# Funcao para executar pragmas em cada conexao
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Configura pragmas do SQLite para cada nova conexao"""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()

# Cria a sessao
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base para os modelos
Base = declarative_base()


def get_db():
    """
    Dependencia para obter uma sessao do banco de dados.
    Usada nas rotas do FastAPI com Depends(get_db).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
