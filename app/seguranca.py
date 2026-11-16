"""
Seguranca do painel: hash de senha (bcrypt) e tokens JWT (PyJWT).

Este modulo NAO conhece HTTP: recebe e devolve dados simples.
`agora` e sempre parametro (nunca datetime.now() aqui) para testar expiracao.
Nunca logamos senha nem token.
"""

from datetime import datetime, timedelta

import bcrypt
import jwt

from app.config import config
from app.erros import CredenciaisInvalidas

ALGORITMO = "HS256"


def gerar_hash(senha: str) -> str:
    """Gera o hash bcrypt da senha (a senha pura nunca e guardada)"""
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar_senha(senha: str, hash_senha: str) -> bool:
    """Confere a senha com o hash guardado; hash malformado devolve False"""
    try:
        return bcrypt.checkpw(senha.encode("utf-8"), hash_senha.encode("utf-8"))
    except ValueError:
        return False


def criar_token(usuario_id: int, papel: str, agora: datetime) -> str:
    """Cria um JWT com sub (id do usuario), papel e expiracao a partir de `agora`"""
    expira = agora + timedelta(minutes=config.jwt_expira_minutos)
    payload = {
        "sub": str(usuario_id),
        "papel": papel,
        "iat": int(agora.timestamp()),
        "exp": int(expira.timestamp()),
    }
    return jwt.encode(payload, config.jwt_segredo, algorithm=ALGORITMO)


def ler_token(token: str, agora: datetime) -> dict:
    """
    Decodifica e valida o token, devolvendo o payload (com 'sub' e 'papel').
    Token adulterado, assinatura invalida ou expirado (exp <= `agora`)
    levantam CredenciaisInvalidas.
    """
    try:
        # verify_exp e verify_iat desligados: o tempo e conferido SO contra o
        # parametro `agora`, nunca contra o relogio da maquina (o PyJWT recusaria
        # um token com iat "no futuro" do relogio real)
        payload = jwt.decode(
            token, config.jwt_segredo, algorithms=[ALGORITMO],
            options={"verify_exp": False, "verify_iat": False},
        )
    except jwt.PyJWTError:
        raise CredenciaisInvalidas("Token invalido ou expirado.")
    exp = payload.get("exp")
    if exp is None or datetime.fromtimestamp(exp) <= agora:
        raise CredenciaisInvalidas("Token invalido ou expirado.")
    return payload
