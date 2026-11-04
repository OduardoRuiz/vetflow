"""
Unico ponto onde as rotas pegam o horario atual do sistema.
Centralizado aqui para os testes conseguirem travar o relogio com monkeypatch
(servicos/ e seguranca.py nunca chamam datetime.now(); eles recebem `agora`).
"""

from datetime import datetime


def agora_local() -> datetime:
    """Devolve o horario local atual (naive)"""
    return datetime.now()
