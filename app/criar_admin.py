"""
Cria o primeiro usuario admin do painel.

Uso:  python -m app.criar_admin
A senha e digitada com getpass (nao aparece na tela) e nunca fica no codigo
nem no historico do shell. Se o e-mail ja existir, mostra erro e sai.
"""

import getpass

from app.db import SessionLocal
from app.erros import ErroDeNegocio
from app.servicos.usuarios import criar_usuario


def main():
    """Pergunta nome, e-mail e senha, e cria o admin chamando o servico de usuarios"""
    nome = input("Nome: ").strip()
    email = input("E-mail: ").strip()
    senha = getpass.getpass("Senha: ")

    db = SessionLocal()
    try:
        usuario = criar_usuario(db, nome=nome, email=email, senha=senha, papel="admin")
        print(f"Admin criado com sucesso: {usuario.email} (id {usuario.id})")
    except ErroDeNegocio as exc:
        # qualquer erro de negocio (e-mail duplicado, senha fraca...) sai com mensagem clara, sem traceback
        print(f"Erro: {exc}")
        raise SystemExit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
