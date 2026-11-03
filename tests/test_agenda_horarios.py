"""
Testes do calculo de horarios livres (app/servicos/agenda.py).

Valores conferidos a mao (slot de 30 min, expediente 08:00-12:00 e
14:00-18:00): consulta de 30 min tem 16 horarios por profissional em dia util
(8 por trecho: 08:00..11:30 e 14:00..17:30); banho e tosa de 120 min tem 10
(5 por trecho: 08:00..10:00 e 14:00..16:00).

Datas usadas: 2026-01-05 e segunda-feira, 2026-01-10 e sabado, 2026-01-11 e
domingo. Configuracoes do schema.sql: antecedencia minima de 2h, janela
maxima de 30 dias.
"""

from datetime import date, datetime, timedelta

import pytest

from app.erros import ErroDeNegocio, ServicoNaoEncontrado
from app.models import (
    AgendaSlots,
    Agendamentos,
    Bloqueios,
    Expediente,
    Profissionais,
    ProfissionalServicos,
)
from app.servicos.agenda import FORMATO_DATA_HORA, listar_horarios_livres

SEGUNDA = date(2026, 1, 5)
SABADO = date(2026, 1, 10)
DOMINGO = date(2026, 1, 11)
# 06:00 + antecedencia de 2h = 08:00: o primeiro horario do dia continua valendo
AGORA = datetime(2026, 1, 5, 6, 0)

MANHA_30 = [f"2026-01-05 {h}" for h in ("08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00", "11:30")]
TARDE_30 = [f"2026-01-05 {h}" for h in ("14:00", "14:30", "15:00", "15:30", "16:00", "16:30", "17:00", "17:30")]
MANHA_120 = [f"2026-01-05 {h}" for h in ("08:00", "08:30", "09:00", "09:30", "10:00")]
TARDE_120 = [f"2026-01-05 {h}" for h in ("14:00", "14:30", "15:00", "15:30", "16:00")]


def _inicios(horarios):
    return [h.inicio for h in horarios]


def _ocupar_slot(db, dados, profissional_id, servico_id, inicio: str, duracao_min: int):
    """Insere agendamento + agenda_slots direto no banco (o servico de criar ainda nao existe)"""
    fim = (datetime.strptime(inicio, FORMATO_DATA_HORA) + timedelta(minutes=duracao_min)).strftime(FORMATO_DATA_HORA)
    agendamento = Agendamentos(
        cliente_id=dados.cliente.id,
        pet_id=dados.pet.id,
        servico_id=servico_id,
        profissional_id=profissional_id,
        data_hora_inicio=inicio,
        data_hora_fim=fim,
    )
    db.add(agendamento)
    db.flush()
    db.add(AgendaSlots(agendamento_id=agendamento.id, profissional_id=profissional_id, slot_inicio=inicio))
    db.commit()


def _add_vet_extra(db, dados):
    """Cria um segundo veterinario ativo, ligado a consulta e com o mesmo expediente"""
    vet2 = Profissionais(nome="Dr. Pedro", tipo="veterinario")
    db.add(vet2)
    db.flush()
    db.add(ProfissionalServicos(profissional_id=vet2.id, servico_id=dados.servico_consulta.id))
    for dia_semana in range(5):  # segunda a sexta, mesmo expediente do fixture
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia_semana, hora_inicio="08:00", hora_fim="12:00"))
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia_semana, hora_inicio="14:00", hora_fim="18:00"))
    db.commit()
    return vet2


def test_excecoes_herdam_de_erro_de_negocio():
    """Todas as excecoes de negocio devem herdar de ErroDeNegocio"""
    from app import erros

    for nome in dir(erros):
        classe = getattr(erros, nome)
        if isinstance(classe, type) and issubclass(classe, Exception) and nome != "ErroDeNegocio":
            assert issubclass(classe, ErroDeNegocio), f"{nome} nao herda de ErroDeNegocio"


def test_dia_util_consulta(db, dados_basicos):
    """Consulta de 30 min em dia util: 16 horarios, so com o veterinario"""
    horarios = listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA)
    assert _inicios(horarios) == MANHA_30 + TARDE_30
    assert all(h.profissional_ids == [dados_basicos.veterinario.id] for h in horarios)


def test_dia_util_banho_e_tosa(db, dados_basicos):
    """Banho e tosa de 120 min em dia util: 10 horarios (5 por trecho), so com o esteticista"""
    horarios = listar_horarios_livres(db, dados_basicos.servico_banho.id, SEGUNDA, AGORA)
    assert _inicios(horarios) == MANHA_120 + TARDE_120
    assert all(h.profissional_ids == [dados_basicos.esteticista.id] for h in horarios)


def test_fim_de_semana_sem_expediente(db, dados_basicos):
    """Sabado e domingo nao tem expediente: lista vazia para os dois servicos"""
    for dia in (SABADO, DOMINGO):
        assert listar_horarios_livres(db, dados_basicos.servico_consulta.id, dia, AGORA) == []
        assert listar_horarios_livres(db, dados_basicos.servico_banho.id, dia, AGORA) == []


def test_bloqueio_parcial_do_profissional(db, dados_basicos):
    """Bloqueio 09:00-10:00 do veterinario remove 09:00 e 09:30 (30 min), mas nao 08:30 nem 10:00"""
    db.add(Bloqueios(
        profissional_id=dados_basicos.veterinario.id,
        data_hora_inicio="2026-01-05 09:00",
        data_hora_fim="2026-01-05 10:00",
        motivo="Folga parcial",
    ))
    db.commit()

    inicios = _inicios(listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA))
    assert len(inicios) == 14
    assert "2026-01-05 09:00" not in inicios
    assert "2026-01-05 09:30" not in inicios
    assert "2026-01-05 08:30" in inicios  # termina 09:00, nao sobrepoe
    assert "2026-01-05 10:00" in inicios  # comeca 10:00, nao sobrepoe


def test_bloqueio_da_loja_inteira(db, dados_basicos):
    """Bloqueio com profissional_id NULL (feriado) tira a manha inteira dos dois servicos"""
    db.add(Bloqueios(
        profissional_id=None,
        data_hora_inicio="2026-01-05 08:00",
        data_hora_fim="2026-01-05 12:00",
        motivo="Feriado",
    ))
    db.commit()

    consulta = listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA)
    assert _inicios(consulta) == TARDE_30
    banho = listar_horarios_livres(db, dados_basicos.servico_banho.id, SEGUNDA, AGORA)
    assert _inicios(banho) == TARDE_120


def test_bloqueio_de_outro_profissional_nao_afeta(db, dados_basicos):
    """Bloqueio do vet2 nao tira horario do vet1; no horario 09:00 sobra so o vet1"""
    vet2 = _add_vet_extra(db, dados_basicos)
    db.add(Bloqueios(
        profissional_id=vet2.id,
        data_hora_inicio="2026-01-05 09:00",
        data_hora_fim="2026-01-05 10:00",
    ))
    db.commit()

    horarios = listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA)
    assert len(horarios) == 16  # os 16 horarios continuam existindo
    por_inicio = {h.inicio: h.profissional_ids for h in horarios}
    assert por_inicio["2026-01-05 09:00"] == [dados_basicos.veterinario.id]
    assert por_inicio["2026-01-05 08:00"] == sorted([dados_basicos.veterinario.id, vet2.id])


def test_slot_ocupado_remove_horario(db, dados_basicos):
    """Slot 09:00 ocupado tira so o inicio 09:00 da consulta de 30 min"""
    _ocupar_slot(db, dados_basicos, dados_basicos.veterinario.id, dados_basicos.servico_consulta.id, "2026-01-05 09:00", 30)

    inicios = _inicios(listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA))
    assert len(inicios) == 15
    assert "2026-01-05 09:00" not in inicios
    assert "2026-01-05 08:30" in inicios
    assert "2026-01-05 09:30" in inicios


def test_slot_ocupado_no_servico_longo(db, dados_basicos):
    """Banho de 120 min ocupa 4 blocos: slot 09:00 ocupado tira os inicios 08:00, 08:30 e 09:00"""
    _ocupar_slot(db, dados_basicos, dados_basicos.esteticista.id, dados_basicos.servico_banho.id, "2026-01-05 09:00", 120)

    inicios = _inicios(listar_horarios_livres(db, dados_basicos.servico_banho.id, SEGUNDA, AGORA))
    assert len(inicios) == 7  # 10 - 3
    assert "2026-01-05 08:00" not in inicios
    assert "2026-01-05 08:30" not in inicios
    assert "2026-01-05 09:00" not in inicios
    assert "2026-01-05 09:30" in inicios  # seus blocos comecam em 09:30
    assert "2026-01-05 10:00" in inicios


def test_dois_profissionais_um_ocupado(db, dados_basicos):
    """Com 2 veterinarios na consulta e o slot 09:00 do vet1 ocupado, 09:00 fica livre so com o vet2"""
    vet2 = _add_vet_extra(db, dados_basicos)
    _ocupar_slot(db, dados_basicos, dados_basicos.veterinario.id, dados_basicos.servico_consulta.id, "2026-01-05 09:00", 30)

    horarios = listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA)
    assert len(horarios) == 16  # nenhum horario some, porque o vet2 cobre o 09:00
    por_inicio = {h.inicio: h.profissional_ids for h in horarios}
    assert por_inicio["2026-01-05 09:00"] == [vet2.id]
    assert por_inicio["2026-01-05 08:00"] == sorted([dados_basicos.veterinario.id, vet2.id])


def test_profissional_inativo_ignorado(db, dados_basicos):
    """Veterinario inativo nao aparece: a consulta fica sem horarios (so ele a fazia)"""
    dados_basicos.veterinario.ativo = 0
    db.commit()

    assert listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA) == []
    # o esteticista continua ativo e o banho continua com 10 horarios
    assert len(listar_horarios_livres(db, dados_basicos.servico_banho.id, SEGUNDA, AGORA)) == 10


def test_antecedencia_minima(db, dados_basicos):
    """Com agora = 10:00 e antecedencia de 2h, so valem inicios >= 12:00: restam os 8 da tarde"""
    agora = datetime(2026, 1, 5, 10, 0)
    horarios = listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, agora)
    assert _inicios(horarios) == TARDE_30


def test_janela_maxima(db, dados_basicos):
    """Janela de 30 dias a partir de 2026-01-05: 2026-02-04 ainda vale, 2026-02-05 nao"""
    dentro = date(2026, 2, 4)   # quarta-feira, 30 dias depois
    fora = date(2026, 2, 5)     # 31 dias depois
    assert len(listar_horarios_livres(db, dados_basicos.servico_consulta.id, dentro, AGORA)) == 16
    assert listar_horarios_livres(db, dados_basicos.servico_consulta.id, fora, AGORA) == []


def test_servico_inexistente(db, dados_basicos):
    """Servico que nao existe levanta ServicoNaoEncontrado"""
    with pytest.raises(ServicoNaoEncontrado):
        listar_horarios_livres(db, 999, SEGUNDA, AGORA)


def test_servico_inativo(db, dados_basicos):
    """Servico inativo tambem levanta ServicoNaoEncontrado"""
    dados_basicos.servico_consulta.ativo = 0
    db.commit()
    with pytest.raises(ServicoNaoEncontrado):
        listar_horarios_livres(db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA)
