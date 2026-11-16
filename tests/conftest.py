"""
Fixtures reutilizaveis dos testes do VetFlow.

O banco de teste e criado EM MEMORIA a partir do schema.sql, que e a fonte da
verdade do projeto. Escolhemos o schema.sql em vez de Base.metadata.create_all()
porque o schema traz tambem o trigger trg_agendamento_libera_slots e os indices
parciais (ex.: ux_endereco_padrao), que nao existem nos models. O teste
test_models_vs_schema.py garante que os models batem exatamente com o schema.
"""

import os
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,  # noqa: F401  (importar o modulo registra todas as tabelas no metadata)
    Clientes,
    Expediente,
    Pets,
    Profissionais,
    ProfissionalServicos,
    Servicos,
)

SCHEMA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema.sql"
)


@pytest.fixture(autouse=True)
def sem_agendador(monkeypatch):
    """Os testes nunca ligam o agendador real (a rotina e testada chamando a funcao)."""
    from app.config import config
    monkeypatch.setattr(config, "agendador_ativo", False)


@pytest.fixture(autouse=True)
def sem_brasilapi(monkeypatch):
    """Testes nunca consultam a BrasilAPI real: por padrao o CEP 'nao da' (remediacao)."""
    from app import cep
    monkeypatch.setattr(cep, "consultar_cep", lambda *a, **k: None)


@pytest.fixture
def engine():
    """
    Engine SQLite em memoria com o schema.sql aplicado.

    StaticPool mantem UMA so conexao: sem ele, cada conexao criaria um banco
    em memoria vazio e o schema nao apareceria para as sessoes. O listener
    abaixo e o mesmo do app/db.py e garante PRAGMA foreign_keys=ON em cada
    conexao (foreign_keys vale por conexao, nao por banco).
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        """Mesmo listener do app/db.py: ativa as chaves estrangeiras por conexao"""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    with engine.connect() as conn:
        versao = conn.execute(text("SELECT sqlite_version()")).scalar()
        if tuple(int(p) for p in versao.split(".")) < (3, 38):
            # json_valid so existe no SQLite a partir da versao 3.38
            schema_sql = schema_sql.replace("CHECK (json_valid(dados_json))", "CHECK (1=1)")
        dbapi_conn = conn.connection
        cursor = dbapi_conn.cursor()
        cursor.executescript(schema_sql)
        dbapi_conn.commit()

    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    """
    Sessao nova a cada teste. Como o fixture `engine` (escopo de funcao) cria
    um banco em memoria NOVO por teste, aqui o commit() e o rollback() do
    servico funcionam de verdade e nao precisam de transacao externa.
    """
    sessao = Session(bind=engine)
    yield sessao
    sessao.close()


@pytest.fixture
def dados_basicos(db):
    """
    Dados de exemplo para os testes de agenda: 1 cliente com 1 pet,
    2 servicos (consulta de 30 min e banho e tosa de 120 min), 2 profissionais
    (1 veterinario e 1 esteticista) ligados aos servicos certos em
    profissional_servicos, e expediente de segunda a sexta, 08:00-12:00 e
    14:00-18:00, para cada profissional.
    """
    cliente = Clientes(nome="Maria Silva", telefone="5511999990000")
    pet = Pets(cliente=cliente, nome="Rex", especie="cao", porte="medio")
    servico_consulta = Servicos(
        nome="Consulta veterinaria",
        categoria="consulta",
        duracao_min=30,
        preco_centavos=15000,
    )
    servico_banho = Servicos(
        nome="Banho e tosa",
        categoria="estetica",
        duracao_min=120,
        preco_centavos=12000,
    )
    veterinario = Profissionais(nome="Dra. Ana Souza", tipo="veterinario")
    esteticista = Profissionais(nome="Carlos Lima", tipo="esteticista")

    db.add_all([cliente, pet, servico_consulta, servico_banho, veterinario, esteticista])
    db.flush()

    db.add(ProfissionalServicos(profissional=veterinario, servico=servico_consulta))
    db.add(ProfissionalServicos(profissional=esteticista, servico=servico_banho))

    for profissional in (veterinario, esteticista):
        for dia_semana in range(5):  # 0 = segunda ... 4 = sexta
            db.add(Expediente(profissional=profissional, dia_semana=dia_semana, hora_inicio="08:00", hora_fim="12:00"))
            db.add(Expediente(profissional=profissional, dia_semana=dia_semana, hora_inicio="14:00", hora_fim="18:00"))

    db.commit()

    return SimpleNamespace(
        cliente=cliente,
        pet=pet,
        servico_consulta=servico_consulta,
        servico_banho=servico_banho,
        veterinario=veterinario,
        esteticista=esteticista,
    )


@pytest.fixture
def loja(db, dados_basicos):
    """
    Produtos de exemplo (racao com estoque 10, areia com estoque 2, xampu sem
    estoque) e um endereco padrao para o cliente dos dados_basicos.
    """
    from app.models import Enderecos, Produtos

    racao = Produtos(nome="Golden Fórmula Adultos", categoria="racao", unidade="15 kg",
                     preco_centavos=18990, estoque=10)
    areia = Produtos(nome="Areia Pipicat Classic", categoria="areia", unidade="4 kg",
                     preco_centavos=2490, estoque=2)
    xampu = Produtos(nome="Shampoo Sanol Dog", categoria="higiene", unidade="500 ml",
                     preco_centavos=1990, estoque=0)
    endereco = Enderecos(cliente_id=dados_basicos.cliente.id, rua="Rua das Flores", numero="123",
                         bairro="Centro", cidade="Sao Paulo", uf="SP", padrao=1)
    db.add_all([racao, areia, xampu, endereco])
    db.commit()
    return SimpleNamespace(racao=racao, areia=areia, xampu=xampu, endereco=endereco,
                           cliente=dados_basicos.cliente, pet=dados_basicos.pet)
