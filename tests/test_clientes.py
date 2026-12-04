"""
Testes do CRUD de clientes, enderecos e pets no painel (servicos + rotas).
Banco em memoria (conftest) + TestClient com override de get_db, como em
test_auth.py. Todas as rotas exigem papel admin.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.erros import ClienteNaoEncontrado, ErroDeNegocio, TelefoneInvalido
from app.erros_http import status_para
from app.main import app
from app.servicos.clientes import normalizar_telefone
from app.servicos.usuarios import criar_usuario


@pytest.fixture
def client(engine):
    """TestClient usando o banco em memoria do conftest (override de get_db)"""
    def _get_db_teste():
        db = Session(bind=engine)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db_teste
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _headers(client, db, papel, email):
    """Cria um usuario do painel e devolve o header Authorization com token"""
    criar_usuario(db, "Usuario", email, "senha123456", papel)
    resp = client.post("/auth/login", data={"username": email, "password": "senha123456"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def headers_admin(client, db):
    return _headers(client, db, "admin", "admin@petshop.com")


@pytest.fixture
def headers_atendente(client, db):
    return _headers(client, db, "atendente", "atendente@petshop.com")


def _criar_cliente(client, headers, nome="Maria Silva", telefone="(11) 99999-0000",
                   email="maria@exemplo.com", consentimento=True):
    return client.post("/clientes", headers=headers, json={
        "nome": nome, "telefone": telefone, "email": email, "consentimento": consentimento,
    })


def _dados_endereco(**kwargs):
    dados = {"rua": "Rua das Flores", "numero": "123", "cidade": "Sao Paulo", "uf": "SP"}
    dados.update(kwargs)
    return dados


# ---------- normalizar_telefone (funcao pura) ----------

@pytest.mark.parametrize("entrada,esperado", [
    ("11999998888", "5511999998888"),        # 11 digitos -> ganha 55
    ("(11) 99999-8888", "5511999998888"),    # com mascara
    ("5511999998888", "5511999998888"),      # 13 digitos com 55 -> mantem
    ("55 11 99999-8888", "5511999998888"),   # 13 digitos com espacos
    ("1133334444", "551133334444"),          # 10 digitos -> ganha 55
    ("55 11 3333-4444", "551133334444"),     # 12 digitos com 55 -> mantem
])
def test_normalizar_telefone_validos(entrada, esperado):
    assert normalizar_telefone(entrada) == esperado


@pytest.mark.parametrize("entrada", [
    "123", "abc", "119999988887777", "5512345", "",
    "111199998888",    # 12 digitos SEM o DDI 55
    "1111999988888",   # 13 digitos SEM o DDI 55
    "5511",            # curto demais
])
def test_normalizar_telefone_invalidos(entrada):
    with pytest.raises(TelefoneInvalido):
        normalizar_telefone(entrada)


def test_status_para_herda_status_da_classe_pai():
    """Uma subclasse de uma excecao mapeada herda o status do pai (via MRO)"""
    class MeuClienteNaoEncontrado(ClienteNaoEncontrado):
        pass

    assert status_para(MeuClienteNaoEncontrado()) == 404
    assert status_para(ClienteNaoEncontrado()) == 404
    assert status_para(TelefoneInvalido()) == 422
    assert status_para(ErroDeNegocio("sem mapeamento")) == 400


# ---------- clientes ----------

def test_criar_cliente_ok(client, db, headers_admin):
    resp = _criar_cliente(client, headers_admin)
    assert resp.status_code == 201
    corpo = resp.json()
    assert corpo["telefone"] == "5511999990000"  # normalizado com DDI
    assert corpo["consentimento_lgpd_em"] is not None  # consentimento gravado com data/hora
    assert corpo["ativo"] is True
    assert "cpf" not in corpo  # a API nunca devolve cpf


def test_criar_cliente_sem_consentimento_422(client, headers_admin):
    assert _criar_cliente(client, headers_admin, consentimento=False).status_code == 422


def test_criar_cliente_telefone_duplicado_409(client, headers_admin):
    assert _criar_cliente(client, headers_admin).status_code == 201
    # mesmo numero em formato diferente -> 409
    resp = _criar_cliente(client, headers_admin, nome="Outra Pessoa", telefone="5511999990000", email="outra@exemplo.com")
    assert resp.status_code == 409


def test_criar_cliente_com_cpf_e_telefone_invalido_422(client, headers_admin):
    # cpf e campo desconhecido: extra='forbid' recusa com 422
    resp = client.post("/clientes", headers=headers_admin, json={
        "nome": "Maria", "telefone": "11999990000", "consentimento": True, "cpf": "12345678900",
    })
    assert resp.status_code == 422
    # telefone invalido -> 422
    assert _criar_cliente(client, headers_admin, telefone="123").status_code == 422


def test_listar_desativar_reativar_cliente(client, db, headers_admin):
    c1 = _criar_cliente(client, headers_admin).json()
    _criar_cliente(client, headers_admin, nome="Joao Souza", telefone="11888880000", email="joao@exemplo.com")

    lista = client.get("/clientes", headers=headers_admin).json()
    assert len(lista) == 2
    assert all("cpf" not in c for c in lista)

    # desativar: some da listagem padrao, aparece com incluir_inativos
    resp = client.post(f"/clientes/{c1['id']}/desativar", headers=headers_admin)
    assert resp.json()["ativo"] is False
    assert len(client.get("/clientes", headers=headers_admin).json()) == 1
    assert len(client.get("/clientes?incluir_inativos=true", headers=headers_admin).json()) == 2

    # reativar: volta
    resp = client.post(f"/clientes/{c1['id']}/reativar", headers=headers_admin)
    assert resp.json()["ativo"] is True
    assert len(client.get("/clientes", headers=headers_admin).json()) == 2

    # filtro por nome
    resp = client.get("/clientes?busca=joao", headers=headers_admin)
    assert [c["nome"] for c in resp.json()] == ["Joao Souza"]


def test_atualizar_cliente(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    resp = client.patch(f"/clientes/{c['id']}", headers=headers_admin,
                        json={"nome": "Maria Souza", "aceita_lembretes": False})
    assert resp.status_code == 200
    assert resp.json()["nome"] == "Maria Souza"
    assert resp.json()["aceita_lembretes"] is False
    # telefone nao pode ser alterado por essa rota (campo nem existe no schema)
    resp = client.patch(f"/clientes/{c['id']}", headers=headers_admin, json={"telefone": "11777770000"})
    assert resp.status_code == 422
    # nome nao aceita null (omitir o campo e permitido, null nao)
    resp = client.patch(f"/clientes/{c['id']}", headers=headers_admin, json={"nome": None})
    assert resp.status_code == 422


# ---------- enderecos ----------

def test_enderecos_primeiro_vira_padrao_e_troca_de_padrao(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    e1 = client.post(f"/clientes/{c['id']}/enderecos", headers=headers_admin,
                     json=_dados_endereco(apelido="Casa")).json()
    e2 = client.post(f"/clientes/{c['id']}/enderecos", headers=headers_admin,
                     json=_dados_endereco(rua="Av. Paulista", apelido="Trabalho")).json()
    assert e1["padrao"] is True   # primeiro vira padrao automaticamente
    assert e2["padrao"] is False

    # definir outro padrao: so pode existir UM (UNIQUE parcial)
    resp = client.post(f"/enderecos/{e2['id']}/padrao", headers=headers_admin)
    assert resp.json()["padrao"] is True
    lista = client.get(f"/clientes/{c['id']}/enderecos", headers=headers_admin).json()
    padroes = [e for e in lista if e["padrao"]]
    assert len(padroes) == 1 and padroes[0]["id"] == e2["id"]
    antigo = [e for e in lista if e["id"] == e1["id"]][0]
    assert antigo["padrao"] is False


def test_atualizar_endereco_e_dono_errado_404(client, headers_admin):
    c1 = _criar_cliente(client, headers_admin).json()
    c2 = _criar_cliente(client, headers_admin, nome="Joao", telefone="11888880000", email="j@exemplo.com").json()
    e1 = client.post(f"/clientes/{c1['id']}/enderecos", headers=headers_admin, json=_dados_endereco()).json()

    resp = client.patch(f"/enderecos/{e1['id']}", headers=headers_admin, json={"rua": "Rua Nova", "numero": "456"})
    assert resp.status_code == 200
    assert resp.json()["rua"] == "Rua Nova"

    # endereco de outro cliente -> 404 (nao revelamos que existe)
    assert client.patch(f"/enderecos/{e1['id']}?cliente_id={c2['id']}", headers=headers_admin,
                        json={"rua": "X"}).status_code == 404
    assert client.post(f"/enderecos/{e1['id']}/padrao?cliente_id={c2['id']}", headers=headers_admin).status_code == 404


def test_endereco_uf_invalida_422(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    assert client.post(f"/clientes/{c['id']}/enderecos", headers=headers_admin,
                       json=_dados_endereco(uf="sp")).status_code == 422
    assert client.post(f"/clientes/{c['id']}/enderecos", headers=headers_admin,
                       json=_dados_endereco(uf="SPA")).status_code == 422


# ---------- pets ----------

def test_criar_e_listar_pet(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    resp = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin,
                       json={"nome": "Rex", "especie": "cao", "porte": "medio"})
    assert resp.status_code == 201
    pet = resp.json()
    assert pet["ativo"] is True and pet["cliente_id"] == c["id"]

    resp = client.get(f"/clientes/{c['id']}/pets", headers=headers_admin)
    assert [p["nome"] for p in resp.json()] == ["Rex"]


def test_pet_especie_invalida_422(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    resp = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin, json={"nome": "Rex", "especie": "dragao"})
    assert resp.status_code == 422


def test_pet_atualizacao_nome_null_422(client, headers_admin):
    """PATCH de pet com nome=null -> 422 (omitir o campo continua permitido)"""
    c = _criar_cliente(client, headers_admin).json()
    pet = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin,
                      json={"nome": "Rex", "especie": "cao"}).json()
    resp = client.patch(f"/pets/{pet['id']}?cliente_id={c['id']}", headers=headers_admin, json={"nome": None})
    assert resp.status_code == 422
    # omitir o nome funciona (atualiza outro campo)
    resp = client.patch(f"/pets/{pet['id']}?cliente_id={c['id']}", headers=headers_admin, json={"raca": "SRD"})
    assert resp.status_code == 200 and resp.json()["raca"] == "SRD"


def test_pet_de_outro_cliente_404(client, headers_admin):
    c1 = _criar_cliente(client, headers_admin).json()
    c2 = _criar_cliente(client, headers_admin, nome="Joao", telefone="11888880000", email="j@exemplo.com").json()
    pet = client.post(f"/clientes/{c1['id']}/pets", headers=headers_admin,
                      json={"nome": "Rex", "especie": "cao"}).json()

    assert client.patch(f"/pets/{pet['id']}?cliente_id={c2['id']}", headers=headers_admin,
                        json={"nome": "X"}).status_code == 404
    assert client.post(f"/pets/{pet['id']}/desativar?cliente_id={c2['id']}", headers=headers_admin).status_code == 404


def test_desativar_e_reativar_pet(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    pet = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin,
                      json={"nome": "Rex", "especie": "cao"}).json()

    resp = client.post(f"/pets/{pet['id']}/desativar?cliente_id={c['id']}", headers=headers_admin)
    assert resp.json()["ativo"] is False
    assert client.get(f"/clientes/{c['id']}/pets", headers=headers_admin).json() == []
    assert len(client.get(f"/clientes/{c['id']}/pets?incluir_inativos=true", headers=headers_admin).json()) == 1

    resp = client.post(f"/pets/{pet['id']}/reativar?cliente_id={c['id']}", headers=headers_admin)
    assert resp.json()["ativo"] is True
    assert len(client.get(f"/clientes/{c['id']}/pets", headers=headers_admin).json()) == 1


def test_cliente_inativo_nao_recebe_pet_novo(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    client.post(f"/clientes/{c['id']}/desativar", headers=headers_admin)
    resp = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin, json={"nome": "Rex", "especie": "cao"})
    assert resp.status_code == 404


# ---------- seguranca ----------

def test_sem_token_401(client):
    assert client.get("/clientes").status_code == 401
    assert client.post("/clientes", json={}).status_code == 401


def test_atendente_403_em_clientes_enderecos_e_pets(client, db, headers_admin, headers_atendente):
    c = _criar_cliente(client, headers_admin).json()
    assert client.get("/clientes", headers=headers_atendente).status_code == 403
    assert client.post(f"/clientes/{c['id']}/enderecos", headers=headers_atendente,
                       json=_dados_endereco()).status_code == 403
    assert client.post(f"/clientes/{c['id']}/pets", headers=headers_atendente,
                       json={"nome": "Rex", "especie": "cao"}).status_code == 403


def test_pet_repetido_do_mesmo_tutor_409(client, headers_admin):
    """Bug real (WhatsApp): o mesmo pet foi cadastrado duas vezes e o bot nao sabia qual usar."""
    c1 = _criar_cliente(client, headers_admin).json()
    c2 = _criar_cliente(client, headers_admin, nome="Joao", telefone="11888880000", email="j@exemplo.com").json()
    assert client.post(f"/clientes/{c1['id']}/pets", headers=headers_admin,
                       json={"nome": "Rex", "especie": "cao"}).status_code == 201
    for nome in ("Rex", "rex", "  REX "):
        assert client.post(f"/clientes/{c1['id']}/pets", headers=headers_admin,
                           json={"nome": nome, "especie": "cao"}).status_code == 409
    assert len(client.get(f"/clientes/{c1['id']}/pets", headers=headers_admin).json()) == 1
    # outro tutor pode ter um Rex
    assert client.post(f"/clientes/{c2['id']}/pets", headers=headers_admin,
                       json={"nome": "Rex", "especie": "cao"}).status_code == 201


def test_pet_desativado_libera_o_nome(client, headers_admin):
    c = _criar_cliente(client, headers_admin).json()
    pet = client.post(f"/clientes/{c['id']}/pets", headers=headers_admin, json={"nome": "Rex", "especie": "cao"}).json()
    client.post(f"/pets/{pet['id']}/desativar?cliente_id={c['id']}", headers=headers_admin)
    assert client.post(f"/clientes/{c['id']}/pets", headers=headers_admin,
                       json={"nome": "Rex", "especie": "cao"}).status_code == 201
