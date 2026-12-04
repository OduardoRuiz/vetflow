"""
Popula o catalogo com mais servicos (para a apresentacao) e liga cada um aos
profissionais do tipo certo: consulta -> veterinario, estetica -> esteticista.
Usa os MESMOS servicos do painel (servicos_catalogo, profissionais); sem SQL na mao.

Seguro de rodar mais de uma vez: servico com o mesmo nome (sem acento/maiusculas)
e vinculo que ja existe sao pulados.

Uso (na pasta do projeto, com o .venv ativo; o banco e o do DATABASE_URL do .env):
    python -m scripts.popular_servicos            # so MOSTRA o que faria
    python -m scripts.popular_servicos --aplicar  # grava
"""

import sys

from app.db import SessionLocal
from app.erros import VinculoJaExiste
from app.models import Expediente
from app.schemas import ServicoEntrada
from app.servicos.nomes import normalizar_nome
from app.servicos.profissionais import adicionar_servico, listar_profissionais
from app.servicos.servicos_catalogo import criar_servico, listar_servicos

# (nome, categoria, duracao em minutos, preco em centavos). Nomes escolhidos para nao
# confundir com os que ja existem ("Consulta veterinaria", "Vacinacao", "Banho", "Banho e tosa").
NOVOS_SERVICOS = [
    ("Retorno", "consulta", 20, 8000),
    ("Vermifugação", "consulta", 15, 4500),
    ("Microchipagem", "consulta", 20, 12000),
    ("Coleta de exames", "consulta", 20, 11000),
    ("Hidratação de pelos", "estetica", 60, 8000),
    ("Corte de unhas", "estetica", 20, 3000),
    ("Escovação dental", "estetica", 30, 4500),
    ("Tosa higiênica", "estetica", 40, 5500),
]
TIPO_POR_CATEGORIA = {"consulta": "veterinario", "estetica": "esteticista"}


def popular(db, aplicar: bool) -> None:
    """Cria os servicos que faltam e liga aos profissionais ativos do tipo certo."""
    existentes = {normalizar_nome(s.nome): s for s in listar_servicos(db, incluir_inativos=True)}
    profissionais = listar_profissionais(db)
    for nome, categoria, duracao, preco in NOVOS_SERVICOS:
        tipo = TIPO_POR_CATEGORIA[categoria]
        quem = [p for p in profissionais if p.tipo == tipo]
        servico = existentes.get(normalizar_nome(nome))
        if servico is not None:
            print(f"= {nome}: ja existe (id {servico.id})")
        elif aplicar:
            servico = criar_servico(db, ServicoEntrada(nome=nome, categoria=categoria,
                                                       duracao_min=duracao, preco_centavos=preco))
            print(f"+ {nome}: criado (id {servico.id}, {duracao} min, R$ {preco / 100:.2f})")
        else:
            print(f"+ {nome}: seria criado ({categoria}, {duracao} min, R$ {preco / 100:.2f})")
        if not quem:
            print(f"  ! nenhum profissional ativo do tipo {tipo}: o servico nao tera horario livre")
        for p in quem:
            if servico is None:
                print(f"  -> seria ligado a {p.nome}")
                continue
            try:
                if aplicar:
                    adicionar_servico(db, p.id, servico.id)
                print(f"  -> {'ligado' if aplicar else 'seria ligado'} a {p.nome}")
            except VinculoJaExiste:
                print(f"  = ja ligado a {p.nome}")
            if not db.query(Expediente).filter(Expediente.profissional_id == p.id).count():
                print(f"  ! {p.nome} nao tem expediente: cadastre para o servico ter horario")


if __name__ == "__main__":
    aplicar = "--aplicar" in sys.argv
    print("GRAVANDO no banco" if aplicar else "Simulacao (nada e gravado). Use --aplicar para gravar.")
    with SessionLocal() as db:
        popular(db, aplicar)
