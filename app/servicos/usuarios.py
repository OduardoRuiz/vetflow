"""
Regras de negocio dos usuarios do painel (cadastro interno e autenticacao).
Nao existe cadastro publico: usuarios sao criados pelo script app/criar_admin.py.
"""

from sqlalchemy.orm import Session

from app.erros import CredenciaisInvalidas, EmailJaCadastrado, SenhaInvalida
from app.models import Usuarios
from app.seguranca import gerar_hash, verificar_senha


def _normalizar_email(email: str) -> str:
    """E-mail e sempre guardado em minusculas e sem espacos nas pontas"""
    return email.strip().lower()


def _validar_senha(senha: str) -> None:
    """Senha precisa ter no minimo 8 caracteres e no maximo 72 bytes em UTF-8 (limite do bcrypt)"""
    if len(senha) < 8 or len(senha.encode("utf-8")) > 72:
        raise SenhaInvalida()


def criar_usuario(db: Session, nome: str, email: str, senha: str, papel: str) -> Usuarios:
    """Cria um usuario do painel com a senha hasheada; e-mail duplicado levanta erro"""
    _validar_senha(senha)  # valida ANTES de gerar o hash
    email = _normalizar_email(email)
    if db.query(Usuarios).filter(Usuarios.email == email).first() is not None:
        raise EmailJaCadastrado(f"O e-mail {email} ja esta cadastrado.")
    usuario = Usuarios(nome=nome, email=email, senha_hash=gerar_hash(senha), papel=papel)
    db.add(usuario)
    db.commit()
    return usuario


def autenticar(db: Session, email: str, senha: str) -> Usuarios:
    """
    Autentica por e-mail + senha. E-mail inexistente, senha errada e usuario
    inativo levantam a MESMA excecao com a MESMA mensagem, para nao revelar
    qual dos tres falhou.
    """
    usuario = db.query(Usuarios).filter(Usuarios.email == _normalizar_email(email)).first()
    if usuario is None or usuario.ativo != 1 or not verificar_senha(senha, usuario.senha_hash):
        raise CredenciaisInvalidas("E-mail ou senha invalidos.")
    return usuario
