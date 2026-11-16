"""
Rotas de autenticacao do painel: POST /auth/login (devolve o JWT) e
GET /auth/eu (devolve o usuario logado). Sem cadastro publico.
A rota pega o relogio em app/relogio.agora_local() e passa como `agora` para seguranca/servicos.
"""

from app import relogio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencias import usuario_atual
from app.erros import ErroDeNegocio
from app.models import Usuarios
from app.schemas import LoginSaida, UsuarioSaida
from app.seguranca import criar_token
from app.servicos.usuarios import autenticar

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginSaida)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """
    Login via formulario OAuth2: o campo 'username' recebe o e-mail.
    Qualquer erro de negocio (credenciais invalidas) vira HTTP 401.
    """
    try:
        usuario = autenticar(db, form.username, form.password)
    except ErroDeNegocio as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    token = criar_token(usuario.id, usuario.papel, relogio.agora_local())
    return LoginSaida(access_token=token, token_type="bearer")


@router.get("/eu", response_model=UsuarioSaida)
def eu(usuario: Usuarios = Depends(usuario_atual)):
    """Devolve os dados do usuario logado (o schema nunca traz senha_hash)"""
    return usuario
