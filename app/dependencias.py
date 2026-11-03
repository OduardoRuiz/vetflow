"""
Dependencias HTTP de autenticacao e autorizacao do painel.
Camada HTTP: le o token, chama seguranca/servicos e traduz o resultado em
codigos HTTP (401 sem token/valido, 403 sem permissao). O datetime.now() vive
só aqui; servicos/ e seguranca.py recebem `agora` por parametro.
"""

from datetime import datetime

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.erros import CredenciaisInvalidas
from app.models import Usuarios
from app.seguranca import ler_token

# tokenUrl aponta para a rota de login (aparece no botao Authorize do /docs)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def usuario_atual(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Usuarios:
    """Valida o token Bearer e devolve o usuario logado (precisa estar ativo)"""
    try:
        payload = ler_token(token, datetime.now())
    except CredenciaisInvalidas as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        )
    usuario = db.query(Usuarios).filter(Usuarios.id == int(payload["sub"])).first()
    if usuario is None or usuario.ativo != 1:
        raise HTTPException(
            status_code=401,
            detail="Usuario nao encontrado ou inativo.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return usuario


def exigir_papel(*papeis: str):
    """Fabrica de dependencia: devolve 403 se o papel do usuario nao estiver na lista"""
    def _dependencia(usuario: Usuarios = Depends(usuario_atual)) -> Usuarios:
        if usuario.papel not in papeis:
            raise HTTPException(status_code=403, detail="Voce nao tem permissao para acessar isso.")
        return usuario
    return _dependencia
