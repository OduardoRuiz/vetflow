"""
Testes de criar_agendamento e cancelar_agendamento (app/servicos/agenda.py).

Datas: 2026-01-05 e segunda-feira, 2026-01-10 e sabado. Configuracoes do
schema.sql: slot de 30 min, antecedencia minima de 2h, janela maxima de 30
dias. AGORA = 2026-01-05 06:00, entao o limite de antecedencia e 08:00.
"""

from datetime import date, datetime

import pytest

from app.erros import (
    AgendamentoJaCancelado,
    AgendamentoNaoCancelavel,
    AgendamentoNaoEncontrado,
    ClienteNaoEncontrado,
    ForaDaJanelaDeAgendamento,
    HorarioIndisponivel,
    PetNaoPertenceAoCliente,
    ServicoNaoEncontrado,
)
from app.models import (
    AgendaSlots,
    Agendamentos,
    Clientes,
    Expediente,
    Pets,
    Profissionais,
    ProfissionalServicos,
)
from app.schemas import AgendamentoCriado
from app.servicos import agenda as agenda_mod
from app.servicos.agenda import cancelar_agendamento, criar_agendamento, listar_horarios_livres

SEGUNDA = date(2026, 1, 5)
SABADO = date(2026, 1, 10)
AGORA = datetime(2026, 1, 5, 6, 0)
NOVE_HORAS = datetime(2026, 1, 5, 9, 0)


def _add_cliente_com_pet(db, nome="Joao Souza", telefone="5511888887777", pet_nome="Mimi"):
    """Cria um segundo cliente com um pet (telefone precisa ser unico)"""
    cliente = Clientes(nome=nome, telefone=telefone)
    db.add(cliente)
    db.flush()
    pet = Pets(cliente_id=cliente.id, nome=pet_nome, especie="gato")
    db.add(pet)
    db.commit()
    return cliente, pet


def _add_vet_extra(db, servico_id):
    """Cria um segundo veterinario ativo, ligado ao servico e com o mesmo expediente"""
    vet2 = Profissionais(nome="Dr. Pedro", tipo="veterinario")
    db.add(vet2)
    db.flush()
    db.add(ProfissionalServicos(profissional_id=vet2.id, servico_id=servico_id))
    for dia_semana in range(5):  # segunda a sexta
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia_semana, hora_inicio="08:00", hora_fim="12:00"))
        db.add(Expediente(profissional_id=vet2.id, dia_semana=dia_semana, hora_inicio="14:00", hora_fim="18:00"))
    db.commit()
    return vet2


def test_criar_consulta_grava_um_slot(db, dados_basicos):
    """Consulta de 30 min grava 1 slot, fim = inicio + 30 min, status 'agendado'"""
    resultado = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    assert isinstance(resultado, AgendamentoCriado)
    assert resultado.status == "agendado"
    assert resultado.profissional_id == dados_basicos.veterinario.id
    assert resultado.data_hora_inicio == "2026-01-05 09:00"
    assert resultado.data_hora_fim == "2026-01-05 09:30"

    slots = db.query(AgendaSlots).filter(AgendaSlots.agendamento_id == resultado.id).all()
    assert [s.slot_inicio for s in slots] == ["2026-01-05 09:00"]
    assert slots[0].profissional_id == dados_basicos.veterinario.id


def test_criar_banho_grava_quatro_slots(db, dados_basicos):
    """Banho e tosa de 120 min com slot de 30 min grava 4 slots e fim = inicio + 120 min"""
    inicio = datetime(2026, 1, 5, 8, 0)
    resultado = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_banho.id, inicio, AGORA,
    )
    assert resultado.data_hora_inicio == "2026-01-05 08:00"
    assert resultado.data_hora_fim == "2026-01-05 10:00"

    slots = db.query(AgendaSlots).filter(AgendaSlots.agendamento_id == resultado.id).all()
    assert sorted(s.slot_inicio for s in slots) == [
        "2026-01-05 08:00", "2026-01-05 08:30", "2026-01-05 09:00", "2026-01-05 09:30",
    ]


def test_mesmo_horario_de_outro_cliente_falha(db, dados_basicos):
    """Outro cliente no mesmo horario do veterinario recebe HorarioIndisponivel"""
    cliente2, pet2 = _add_cliente_com_pet(db)
    criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, cliente2.id, pet2.id,
            dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
        )


def test_sobreposicao_de_servico_longo(db, dados_basicos):
    """Banho as 08:00 ocupa ate 09:30: 09:00 falha (sobrepoe), 10:00 funciona"""
    inicio_8h = datetime(2026, 1, 5, 8, 0)
    criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_banho.id, inicio_8h, AGORA,
    )
    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_banho.id, datetime(2026, 1, 5, 9, 0), AGORA,
        )
    resultado = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_banho.id, datetime(2026, 1, 5, 10, 0), AGORA,
    )
    assert resultado.data_hora_inicio == "2026-01-05 10:00"


def test_dois_profissionais_distribuem_o_mesmo_horario(db, dados_basicos):
    """Com 2 veterinarios: 1o agendamento vai para o 1o, o 2o para o outro, o 3o falha"""
    vet2 = _add_vet_extra(db, dados_basicos.servico_consulta.id)
    cliente2, pet2 = _add_cliente_com_pet(db)

    ag1 = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    ag2 = criar_agendamento(
        db, cliente2.id, pet2.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    assert ag1.profissional_id == dados_basicos.veterinario.id
    assert ag2.profissional_id == vet2.id

    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
        )


def test_fora_do_expediente_falha(db, dados_basicos):
    """12:30 (entre turnos) e sabado de manha nao sao horarios validos"""
    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, datetime(2026, 1, 5, 12, 30), AGORA,
        )
    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, datetime(2026, 1, 10, 9, 0), AGORA,
        )


def test_fora_da_janela_e_antecedencia_minima(db, dados_basicos):
    """Fora da janela maxima e antes da antecedencia levantam ForaDaJanelaDeAgendamento, com mensagens diferentes"""
    with pytest.raises(ForaDaJanelaDeAgendamento) as exc_janela:
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, datetime(2026, 2, 5, 9, 0), AGORA,  # 31 dias depois
        )
    with pytest.raises(ForaDaJanelaDeAgendamento) as exc_antecedencia:
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, datetime(2026, 1, 5, 7, 0), AGORA,  # 1h < 2h
        )
    assert str(exc_janela.value) != str(exc_antecedencia.value)


def test_pet_de_outro_cliente(db, dados_basicos):
    """Pet que nao pertence ao cliente levanta PetNaoPertenceAoCliente"""
    cliente2, pet2 = _add_cliente_com_pet(db)
    with pytest.raises(PetNaoPertenceAoCliente):
        criar_agendamento(
            db, dados_basicos.cliente.id, pet2.id,
            dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
        )
    assert cliente2.id != dados_basicos.cliente.id


def test_cliente_e_servico_inexistentes(db, dados_basicos):
    """Cliente inexistente levanta ClienteNaoEncontrado; servico inexistente, ServicoNaoEncontrado"""
    with pytest.raises(ClienteNaoEncontrado):
        criar_agendamento(
            db, 999, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
        )
    with pytest.raises(ServicoNaoEncontrado):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            999, NOVE_HORAS, AGORA,
        )


def test_cancelar_libera_slots_e_horario_volta(db, dados_basicos):
    """Cancelar muda o status, o trigger apaga os slots e o horario volta a aparecer na listagem"""
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    assert db.query(AgendaSlots).count() == 1
    assert "2026-01-05 09:00" not in [h.inicio for h in listar_horarios_livres(
        db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA
    )]

    cancelado = cancelar_agendamento(db, ag.id)
    assert cancelado.status == "cancelado"
    assert db.query(AgendaSlots).count() == 0  # apagado pelo trigger, nao pelo codigo
    assert "2026-01-05 09:00" in [h.inicio for h in listar_horarios_livres(
        db, dados_basicos.servico_consulta.id, SEGUNDA, AGORA
    )]


def test_cancelar_duas_vezes_falha(db, dados_basicos):
    """Cancelar de novo levanta AgendamentoJaCancelado"""
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    cancelar_agendamento(db, ag.id)
    with pytest.raises(AgendamentoJaCancelado):
        cancelar_agendamento(db, ag.id)


def test_cancelar_de_outro_cliente_nao_revela_que_existe(db, dados_basicos):
    """cliente_id de outro dono levanta AgendamentoNaoEncontrado (mesma mensagem de inexistente)"""
    cliente2, _ = _add_cliente_com_pet(db)
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    with pytest.raises(AgendamentoNaoEncontrado):
        cancelar_agendamento(db, ag.id, cliente_id=cliente2.id)
    with pytest.raises(AgendamentoNaoEncontrado):
        cancelar_agendamento(db, 999)


def test_cancelar_concluido_nao_pode(db, dados_basicos):
    """Status 'concluido' levanta AgendamentoNaoCancelavel"""
    ag = criar_agendamento(
        db, dados_basicos.cliente.id, dados_basicos.pet.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
    )
    agendamento = db.query(Agendamentos).filter(Agendamentos.id == ag.id).one()
    agendamento.status = "concluido"
    db.commit()
    with pytest.raises(AgendamentoNaoCancelavel):
        cancelar_agendamento(db, ag.id)


def test_corrida_o_unique_do_banco_barra_sem_agendamento_orfao(db, dados_basicos, monkeypatch):
    """
    TESTE DE CORRIDA: monkeypatch faz a consulta de horarios livres "passar"
    num slot ja ocupado. O UNIQUE (profissional_id, slot_inicio) barra no banco:
    esperamos HorarioIndisponivel e NENHUM agendamento/slot orfao.
    """
    cliente2, pet2 = _add_cliente_com_pet(db)
    criar_agendamento(
        db, cliente2.id, pet2.id,
        dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,  # ocupa 09:00 do veterinario
    )
    antes_agendamentos = db.query(Agendamentos).count()
    antes_slots = db.query(AgendaSlots).count()

    monkeypatch.setattr(
        agenda_mod,
        "_horarios_livres_do_profissional",
        lambda *args, **kwargs: [NOVE_HORAS],  # finge que 09:00 esta livre
    )
    # espia o rollback: so o ramo do IntegrityError chama rollback na sessao
    rollbacks = {"n": 0}
    rollback_original = db.rollback

    def rollback_espia():
        rollbacks["n"] += 1
        return rollback_original()

    monkeypatch.setattr(db, "rollback", rollback_espia)

    with pytest.raises(HorarioIndisponivel):
        criar_agendamento(
            db, dados_basicos.cliente.id, dados_basicos.pet.id,
            dados_basicos.servico_consulta.id, NOVE_HORAS, AGORA,
        )

    assert rollbacks["n"] >= 1  # o UNIQUE barrou de verdade, nao foi falta de candidato
    assert db.query(Agendamentos).count() == antes_agendamentos
    assert db.query(AgendaSlots).count() == antes_slots
