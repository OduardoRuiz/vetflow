"""
Informacoes da clinica (endereco, horario, contato, pagamento, entrega...)
que o bot consulta. Ficam num arquivo de texto (app/dados/clinica.md):
para mudar, edita o arquivo; nao precisa reiniciar.
"""

from pathlib import Path

from app.erros import InformacoesClinicaIndisponiveis

ARQUIVO_CLINICA = Path(__file__).resolve().parent.parent / "dados" / "clinica.md"


def ler_informacoes_clinica(arquivo: Path = ARQUIVO_CLINICA) -> str:
    """Texto do arquivo, sem espacos nas pontas. Sem arquivo ou vazio -> InformacoesClinicaIndisponiveis."""
    try:
        texto = arquivo.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise InformacoesClinicaIndisponiveis() from None
    if not texto:
        raise InformacoesClinicaIndisponiveis()
    return texto
