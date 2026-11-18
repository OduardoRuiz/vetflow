"""Testes de app/servicos/clinica.py: leitura do arquivo com as informacoes da clinica."""

import pytest

from app.erros import InformacoesClinicaIndisponiveis
from app.servicos.clinica import ARQUIVO_CLINICA, ler_informacoes_clinica


def test_arquivo_real_tem_o_que_o_bot_precisa():
    texto = ler_informacoes_clinica()
    assert "Avenida Duque de Caxias, 925" in texto
    assert "pronto-socorro veterinário 24h" in texto and "Não indicar nenhum hospital" in texto
    assert "Entrega grátis" in texto and "não envia link nem chave Pix" in texto


def test_arquivo_real_fica_em_app_dados():
    assert ARQUIVO_CLINICA.parts[-3:] == ("app", "dados", "clinica.md")


def test_le_o_arquivo_informado_sem_espacos_nas_pontas(tmp_path):
    arquivo = tmp_path / "clinica.md"
    arquivo.write_text("\n  Rua X, 1 – São Paulo  \n\n", encoding="utf-8")
    assert ler_informacoes_clinica(arquivo) == "Rua X, 1 – São Paulo"


def test_arquivo_ausente_levanta_erro(tmp_path):
    with pytest.raises(InformacoesClinicaIndisponiveis):
        ler_informacoes_clinica(tmp_path / "nao_existe.md")


def test_arquivo_vazio_levanta_erro(tmp_path):
    arquivo = tmp_path / "clinica.md"
    arquivo.write_text("  \n\t\n", encoding="utf-8")
    with pytest.raises(InformacoesClinicaIndisponiveis):
        ler_informacoes_clinica(arquivo)
