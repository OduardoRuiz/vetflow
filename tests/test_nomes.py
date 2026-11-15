"""
Testes de app/servicos/nomes.py e das buscas por nome (servico e pet) usadas
pelo bot. Origem: bug real em que a IA "chutou" o id e agendou Vacinacao
quando o tutor pediu banho. Agora a IA manda nomes e o codigo resolve.
"""

import pytest

from app.erros import NomeAmbiguo, PetNaoEncontrado, ServicoNaoEncontrado
from app.models import Pets, Servicos
from app.servicos.nomes import escolher_por_nome, normalizar_nome
from app.servicos.pets import buscar_pet_por_nome
from app.servicos.servicos_catalogo import buscar_servico_por_nome


def nome_de(x):
    return x


def test_normalizar_nome():
    assert normalizar_nome("  Vacinação  Anual ") == "vacinacao anual"
    assert normalizar_nome("CÃO") == "cao"


@pytest.mark.parametrize("procurado,esperado", [
    ("banho", "Banho"),                    # igual ganha de "contido" (o bug real)
    ("BANHO", "Banho"),
    ("banho e tosa", "Banho e tosa"),
    ("tosa", "Banho e tosa"),              # contido em um so
    ("vacinacao", "Vacinação"),            # sem acento
    ("vacina", "Vacinação"),
])
def test_escolher_por_nome(procurado, esperado):
    itens = ["Banho", "Banho e tosa", "Vacinação", "Consulta veterinária"]
    assert escolher_por_nome(itens, procurado, nome_de) == esperado


def test_escolher_por_nome_ambiguo():
    with pytest.raises(NomeAmbiguo, match="Banho e hidratacao, Banho e tosa"):
        escolher_por_nome(["Banho e tosa", "Banho e hidratacao"], "banho", nome_de)


def test_escolher_por_nome_iguais_repetidos_e_ambiguo():
    with pytest.raises(NomeAmbiguo):
        escolher_por_nome(["Rex", "rex"], "Rex", nome_de)


@pytest.mark.parametrize("procurado", ["hotel", "", "   "])
def test_escolher_por_nome_nenhum(procurado):
    assert escolher_por_nome(["Banho"], procurado, nome_de) is None


# ---------- servicos ----------

@pytest.fixture
def com_banho(db, dados_basicos):
    banho = Servicos(nome="Banho", categoria="estetica", duracao_min=60, preco_centavos=7000)
    db.add(banho)
    db.commit()
    return banho


def test_buscar_servico_banho_nao_confunde_com_banho_e_tosa(db, com_banho):
    assert buscar_servico_por_nome(db, "banho").id == com_banho.id


def test_buscar_servico_inexistente_lista_os_disponiveis(db, dados_basicos):
    with pytest.raises(ServicoNaoEncontrado, match="Servicos: .*Consulta veterinaria"):
        buscar_servico_por_nome(db, "hotelzinho")


def test_buscar_servico_ignora_inativo(db, dados_basicos):
    dados_basicos.servico_banho.ativo = 0
    db.commit()
    with pytest.raises(ServicoNaoEncontrado):
        buscar_servico_por_nome(db, "banho e tosa")


# ---------- pets ----------

def test_buscar_pet_por_nome(db, dados_basicos):
    assert buscar_pet_por_nome(db, dados_basicos.cliente.id, "rex").id == dados_basicos.pet.id


def test_buscar_pet_sem_nome_com_um_pet_so(db, dados_basicos):
    assert buscar_pet_por_nome(db, dados_basicos.cliente.id, None).id == dados_basicos.pet.id


def test_buscar_pet_sem_nome_com_dois_pets_pede_o_nome(db, dados_basicos):
    db.add(Pets(cliente_id=dados_basicos.cliente.id, nome="Luna", especie="gato"))
    db.commit()
    with pytest.raises(PetNaoEncontrado, match="Informe o nome"):
        buscar_pet_por_nome(db, dados_basicos.cliente.id, None)


def test_buscar_pet_sem_pets(db, dados_basicos):
    dados_basicos.pet.ativo = 0
    db.commit()
    with pytest.raises(PetNaoEncontrado, match="nao tem pets"):
        buscar_pet_por_nome(db, dados_basicos.cliente.id, None)


def test_buscar_pet_de_outro_cliente_nao_acha(db, dados_basicos):
    from app.models import Clientes
    outro = Clientes(nome="Bruno", telefone="5511900000002")
    db.add_all([outro, Pets(cliente=outro, nome="Mimi", especie="gato")])
    db.commit()
    with pytest.raises(PetNaoEncontrado, match="Pets do tutor: Rex"):
        buscar_pet_por_nome(db, dados_basicos.cliente.id, "Mimi")
