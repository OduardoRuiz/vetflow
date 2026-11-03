"""
Testes do login do painel: seguranca (hash bcrypt + JWT), servico de usuarios
e rotas /auth. Usam o banco em memoria do conftest; o TestClient sobrescreve
a dependencia get_db para nunca tocar no banco real.
"""

from datetime import datetime, timedelta

import jwt as pyjwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import config
from app.db import get_db
from app.dependencias import exigir_papel
from app.erros import CredenciaisInvalidas, EmailJaCadastrado, SenhaInvalida
from app.main import app
from app.models import Usuarios
from app.seguranca import criar_token, gerar_hash, ler_token, verificar_senha
from app.servicos.usuarios import autenticar, criar_usuario

AGORA = datetime(2026, 1, 5, 12, 0)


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


# Rota de teste protegida por papel, para exercitar o exigir_papel("admin")
@app.get("/__teste_somente_admin__")
def __teste_somente_admin__(usuario: Usuarios = Depends(exigir_papel("admin"))):
    return {"ok": True}


def _login(client, email, senha):
    """Chama POST /auth/login no formato de formulario (username = e-mail)"""
    return client.post("/auth/login", data={"username": email, "password": senha})


def test_hash_nao_e_igual_a_senha_e_verificacao_funciona():
    """O hash bcrypt nao e a senha pura e verificar_senha aceita/recusa corretamente"""
    hash_senha = gerar_hash("senha-secreta-123")
    assert hash_senha != "senha-secreta-123"
    assert verificar_senha("senha-secreta-123", hash_senha)
    assert not verificar_senha("outra-senha", hash_senha)


def test_criar_usuario_normaliza_email(db):
    """E-mail e guardado em minusculas e sem espacos; a senha vai hasheada"""
    usuario = criar_usuario(db, "Admin", "  Admin@PETSHOP.com ", "senha123", "admin")
    assert usuario.email == "admin@petshop.com"
    assert usuario.senha_hash != "senha123"
    assert usuario.papel == "admin"


def test_senha_curta_falha(db):
    """Senha com menos de 8 caracteres levanta SenhaInvalida"""
    with pytest.raises(SenhaInvalida):
        criar_usuario(db, "Admin", "admin@petshop.com", "1234567", "admin")


def test_senha_longa_demais_falha(db):
    """Senha com 73 bytes em UTF-8 passa do limite do bcrypt e levanta SenhaInvalida"""
    with pytest.raises(SenhaInvalida):
        criar_usuario(db, "Admin", "admin@petshop.com", "a" * 73, "admin")


def test_senha_de_72_bytes_funciona(db):
    """Senha com exatamente 72 bytes (36 caracteres 'á' = 2 bytes cada) e aceita"""
    usuario = criar_usuario(db, "Admin", "admin@petshop.com", "á" * 36, "admin")
    assert usuario.id is not None
    # 8 caracteres no minimo: 4 caracteres (8 bytes) ainda falha pela regra de caracteres
    with pytest.raises(SenhaInvalida):
        criar_usuario(db, "Outro", "outro@petshop.com", "á" * 4, "admin")


def test_segredo_jwt_curto_falha_na_config():
    """JWT_SEGREDO com menos de 32 caracteres nem deixa o app subir (ValidationError)"""
    from pydantic import ValidationError

    from app.config import Config

    with pytest.raises(ValidationError):
        Config(jwt_segredo="curto-demais")


def test_email_duplicado_falha(db):
    """E-mail repetido (mesmo em maiusculas/com espacos) levanta EmailJaCadastrado"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    with pytest.raises(EmailJaCadastrado):
        criar_usuario(db, "Outro", " ADMIN@petshop.com ", "outrasenha", "atendente")


def test_autenticar_com_email_normalizado(db):
    """Login funciona mesmo com e-mail em maiusculas e com espacos"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    usuario = autenticar(db, " ADMIN@petshop.com ", "senha123")
    assert usuario.email == "admin@petshop.com"


def test_autenticar_mesma_mensagem_nos_tres_casos(db):
    """Senha errada, e-mail inexistente e usuario inativo dao a MESMA excecao e mensagem"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")

    with pytest.raises(CredenciaisInvalidas) as exc1:
        autenticar(db, "admin@petshop.com", "senha-errada")
    with pytest.raises(CredenciaisInvalidas) as exc2:
        autenticar(db, "ninguem@petshop.com", "senha123")

    usuario = db.query(Usuarios).filter(Usuarios.email == "admin@petshop.com").one()
    usuario.ativo = 0
    db.commit()
    with pytest.raises(CredenciaisInvalidas) as exc3:
        autenticar(db, "admin@petshop.com", "senha123")

    assert str(exc1.value) == str(exc2.value) == str(exc3.value)


def test_token_valido_expirado_e_adulterado():
    """Token bom e lido; expirado (passou de jwt_expira_minutos) e adulterado sao recusados"""
    token = criar_token(7, "admin", AGORA)
    payload = ler_token(token, AGORA)
    assert payload["sub"] == "7"
    assert payload["papel"] == "admin"

    # dentro da validade (479 min de 480) ainda vale
    assert ler_token(token, AGORA + timedelta(minutes=config.jwt_expira_minutos - 1))["sub"] == "7"
    # depois de 481 min, expirado
    with pytest.raises(CredenciaisInvalidas):
        ler_token(token, AGORA + timedelta(minutes=config.jwt_expira_minutos + 1))
    # token adulterado
    with pytest.raises(CredenciaisInvalidas):
        ler_token(token + "adulterado", AGORA)
    # token assinado com outro segredo
    falso = pyjwt.encode(
        {"sub": "7", "papel": "admin", "exp": int((AGORA + timedelta(hours=1)).timestamp())},
        "outro-segredo-bem-longo-para-o-teste-0123456789",
        algorithm="HS256",
    )
    with pytest.raises(CredenciaisInvalidas):
        ler_token(falso, AGORA)


def test_fronteira_da_expiracao_do_token():
    """Token criado em T expira em T + jwt_expira_minutos: exp-1s vale, exp exato e exp+1s falham"""
    token = criar_token(7, "admin", AGORA)
    exp = AGORA + timedelta(minutes=config.jwt_expira_minutos)
    # 1 segundo antes de expirar: ainda vale
    assert ler_token(token, exp - timedelta(seconds=1))["sub"] == "7"
    # no instante exato do exp: expirado
    with pytest.raises(CredenciaisInvalidas):
        ler_token(token, exp)
    # 1 segundo depois do exp: expirado
    with pytest.raises(CredenciaisInvalidas):
        ler_token(token, exp + timedelta(seconds=1))


def test_rota_eu_usuario_desativado_401(client, db):
    """Token válido de usuário que depois foi desativado (ativo=0) recebe 401 em /auth/eu"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    token = _login(client, "admin@petshop.com", "senha123").json()["access_token"]
    usuario = db.query(Usuarios).filter(Usuarios.email == "admin@petshop.com").one()
    usuario.ativo = 0
    db.commit()

    resp = client.get("/auth/eu", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_rota_eu_token_de_usuario_inexistente_401(client, db):
    """Token válido (assinatura ok) com sub de id que não existe no banco recebe 401"""
    token = criar_token(999, "admin", datetime.now())  # datetime.now() só no teste; a rota valida com o agora real
    resp = client.get("/auth/eu", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_rota_login_devolve_token(client, db):
    """POST /auth/login com credenciais certas devolve access_token bearer (sem senha no corpo)"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    resp = _login(client, "admin@petshop.com", "senha123")
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["token_type"] == "bearer"
    assert corpo["access_token"]
    assert "senha_hash" not in corpo and "password" not in corpo


def test_rota_login_credenciais_erradas_401(client, db):
    """Senha errada ou e-mail inexistente no login devolvem 401"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    assert _login(client, "admin@petshop.com", "errada").status_code == 401
    assert _login(client, "ninguem@petshop.com", "senha123").status_code == 401


def test_rota_eu_sem_token_401_com_token_200_sem_senha_hash(client, db):
    """GET /auth/eu: sem token -> 401; com token -> 200 e sem senha_hash na resposta"""
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")
    assert client.get("/auth/eu").status_code == 401

    token = _login(client, "admin@petshop.com", "senha123").json()["access_token"]
    resp = client.get("/auth/eu", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    corpo = resp.json()
    assert corpo["email"] == "admin@petshop.com"
    assert corpo["papel"] == "admin"
    assert "senha_hash" not in corpo


def test_exigir_papel_devolve_403_para_papel_errado(client, db):
    """Rota protegida por exigir_papel('admin'): atendente recebe 403, admin recebe 200"""
    criar_usuario(db, "Atendente", "atendente@petshop.com", "senha123", "atendente")
    criar_usuario(db, "Admin", "admin@petshop.com", "senha123", "admin")

    token_atendente = _login(client, "atendente@petshop.com", "senha123").json()["access_token"]
    token_admin = _login(client, "admin@petshop.com", "senha123").json()["access_token"]

    resp = client.get("/__teste_somente_admin__", headers={"Authorization": f"Bearer {token_atendente}"})
    assert resp.status_code == 403
    resp = client.get("/__teste_somente_admin__", headers={"Authorization": f"Bearer {token_admin}"})
    assert resp.status_code == 200
