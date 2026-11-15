"""
Encontra um cadastro pelo NOME digitado (ex.: "banho" -> servico Banho).
Usado pelo bot: a IA manda nomes, nunca ids. Regra unica para servicos e pets:
1) nome igual (sem acento/maiusculas) -> esse;
2) senao, nome contido -> se for so um, esse; se forem varios -> NomeAmbiguo;
3) nenhum -> None (quem chama decide o erro).
"""

import unicodedata
from typing import Callable, TypeVar

from app.erros import NomeAmbiguo

T = TypeVar("T")


def normalizar_nome(texto: str) -> str:
    """'  Vacinação ' -> 'vacinacao'"""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(sem_acento.lower().split())


def escolher_por_nome(itens: list[T], nome: str, nome_de: Callable[[T], str]) -> T | None:
    """Aplica a regra acima em `itens`; `nome_de` diz qual e o nome de cada item."""
    procurado = normalizar_nome(nome)
    if not procurado:
        return None
    iguais = [i for i in itens if normalizar_nome(nome_de(i)) == procurado]
    # Nome igual tem prioridade: "banho" escolhe "Banho" mesmo existindo "Banho e tosa"
    candidatos = iguais or [i for i in itens if procurado in normalizar_nome(nome_de(i))]
    if len(candidatos) == 1:
        return candidatos[0]
    if len(candidatos) > 1:
        nomes = ", ".join(sorted(nome_de(i) for i in candidatos))
        raise NomeAmbiguo(f"Mais de um cadastro combina com '{nome}': {nomes}. Pergunte qual.")
    return None
