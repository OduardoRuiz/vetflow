"""
Regras de negocio da agenda: calculo de horarios livres.

Horarios livres NAO sao gravados no banco: sao calculados a partir do
expediente, dos bloqueios e dos slots ja ocupados (agenda_slots).
Nenhuma regra de negocio fica fora desta camada.
"""

import math
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.erros import (
    AgendamentoJaCancelado,
    AgendamentoNaoCancelavel,
    AgendamentoNaoEncontrado,
    ClienteNaoEncontrado,
    ConfiguracaoAusente,
    ForaDaJanelaDeAgendamento,
    HorarioIndisponivel,
    PetNaoPertenceAoCliente,
    ServicoNaoEncontrado,
    TransicaoInvalida,
)
from app.models import (
    AgendaSlots,
    Agendamentos,
    Bloqueios,
    Clientes,
    Configuracoes,
    Expediente,
    Pets,
    Profissionais,
    ProfissionalServicos,
    Servicos,
)
from app.constantes import FORMATO_DATA_HORA, FORMATO_HORA  # reexportado aqui (testes importam daqui)
from app.schemas import AgendamentoCriado, AgendamentoDetalhe, HorarioLivre


def ler_configuracoes(db: Session) -> tuple[int, int, int]:
    """
    Le slot_minutos, antecedencia_min_horas e janela_max_dias da tabela
    configuracoes. Devolve a tupla (slot_minutos, antecedencia_horas, janela_max_dias).
    """
    valores = {c.chave: c.valor for c in db.query(Configuracoes).all()}
    try:
        slot_minutos = int(valores["slot_minutos"])
        antecedencia_horas = int(valores["antecedencia_min_horas"])
        janela_max_dias = int(valores["janela_max_dias"])
    except KeyError as exc:
        raise ConfiguracaoAusente(f"Configuracao obrigatoria ausente no banco: {exc.args[0]}")
    return slot_minutos, antecedencia_horas, janela_max_dias


def _data_dentro_da_janela(data: date, agora: datetime, janela_max_dias: int) -> bool:
    """Verdadeiro se a data nao passa de hoje (a data de `agora`) + janela_max_dias"""
    return data <= agora.date() + timedelta(days=janela_max_dias)


def _horarios_livres_do_profissional(
    db: Session,
    profissional_id: int,
    duracao_min: int,
    data: date,
    agora: datetime,
    slot_minutos: int,
    antecedencia_horas: int,
) -> list[datetime]:
    """
    Devolve os inicios livres de UM profissional em um dia, em datetimes
    ordenados. O criar_agendamento (etapa 2B-2) reutiliza esta funcao.
    """
    expedientes = (
        db.query(Expediente)
        .filter(
            Expediente.profissional_id == profissional_id,
            Expediente.dia_semana == data.weekday(),  # 0 = segunda
        )
        .all()
    )
    if not expedientes:
        return []

    # Slots ocupados e bloqueios do dia: UMA consulta cada, nao uma por horario
    inicio_dia = datetime.combine(data, time.min)
    fim_dia = inicio_dia + timedelta(days=1)
    ocupados = {
        linha[0]
        for linha in db.query(AgendaSlots.slot_inicio)
        .filter(
            AgendaSlots.profissional_id == profissional_id,
            AgendaSlots.slot_inicio >= inicio_dia.strftime(FORMATO_DATA_HORA),
            AgendaSlots.slot_inicio < fim_dia.strftime(FORMATO_DATA_HORA),
        )
        .all()
    }
    # Bloqueio do profissional OU da loja inteira (profissional_id NULL)
    bloqueios = [
        (
            datetime.strptime(b.data_hora_inicio, FORMATO_DATA_HORA),
            datetime.strptime(b.data_hora_fim, FORMATO_DATA_HORA),
        )
        for b in db.query(Bloqueios)
        .filter(
            or_(Bloqueios.profissional_id == profissional_id, Bloqueios.profissional_id.is_(None)),
            Bloqueios.data_hora_inicio < fim_dia.strftime(FORMATO_DATA_HORA),
            Bloqueios.data_hora_fim > inicio_dia.strftime(FORMATO_DATA_HORA),
        )
        .all()
    ]

    n_blocos = math.ceil(duracao_min / slot_minutos)
    limite_antecedencia = agora + timedelta(hours=antecedencia_horas)
    livres: list[datetime] = []

    for exp in expedientes:
        inicio_trecho = datetime.combine(data, datetime.strptime(exp.hora_inicio, FORMATO_HORA).time())
        fim_trecho = datetime.combine(data, datetime.strptime(exp.hora_fim, FORMATO_HORA).time())
        candidato = inicio_trecho
        # o servico inteiro precisa caber dentro do trecho do expediente
        while candidato + timedelta(minutes=duracao_min) <= fim_trecho:
            fim_candidato = candidato + timedelta(minutes=duracao_min)
            blocos = [
                (candidato + timedelta(minutes=slot_minutos * i)).strftime(FORMATO_DATA_HORA)
                for i in range(n_blocos)
            ]
            ocupado = any(bloco in ocupados for bloco in blocos)
            sobrepoe_bloqueio = any(
                b_inicio < fim_candidato and b_fim > candidato for b_inicio, b_fim in bloqueios
            )
            if candidato >= limite_antecedencia and not ocupado and not sobrepoe_bloqueio:
                livres.append(candidato)
            candidato += timedelta(minutes=slot_minutos)

    return livres


def listar_horarios_livres(
    db: Session,
    servico_id: int,
    data: date,
    agora: datetime,
) -> list[HorarioLivre]:
    """
    Calcula os horarios livres de um servico em uma data, juntando os
    profissionais por horario: se 2 profissionais podem no mesmo inicio,
    devolve UM HorarioLivre com os 2 ids. Lista ordenada por horario.

    `agora` e SEMPRE parametro (nunca datetime.now() aqui) para ser testavel.
    Fora da janela maxima ou sem antecedencia minima, devolve lista vazia.
    """
    servico = db.query(Servicos).filter(Servicos.id == servico_id).first()
    if servico is None or servico.ativo != 1:
        raise ServicoNaoEncontrado(f"Servico {servico_id} nao encontrado ou inativo.")

    slot_minutos, antecedencia_horas, janela_max_dias = ler_configuracoes(db)

    # janela maxima: a data nao pode passar de hoje + janela_max_dias
    if not _data_dentro_da_janela(data, agora, janela_max_dias):
        return []

    profissionais = (
        db.query(Profissionais)
        .join(ProfissionalServicos, ProfissionalServicos.profissional_id == Profissionais.id)
        .filter(ProfissionalServicos.servico_id == servico_id, Profissionais.ativo == 1)
        .all()
    )

    por_horario: dict[str, set[int]] = {}
    for profissional in profissionais:
        for inicio in _horarios_livres_do_profissional(
            db, profissional.id, servico.duracao_min, data, agora, slot_minutos, antecedencia_horas
        ):
            por_horario.setdefault(inicio.strftime(FORMATO_DATA_HORA), set()).add(profissional.id)

    return [
        HorarioLivre(inicio=inicio, profissional_ids=sorted(ids))
        for inicio, ids in sorted(por_horario.items())
    ]


def criar_agendamento(
    db: Session,
    cliente_id: int,
    pet_id: int,
    servico_id: int,
    inicio: datetime,
    agora: datetime,
    origem: str = "whatsapp",
    observacoes: str | None = None,
) -> AgendamentoCriado:
    """
    Cria um agendamento e os slots que ele ocupa na MESMA transacao.
    A garantia contra duplo agendamento e o UNIQUE (profissional_id, slot_inicio)
    do banco: se a gravacao falhar com IntegrityError, faz rollback e tenta o
    proximo profissional; se acabarem os candidatos, levanta HorarioIndisponivel.
    Nunca confiamos so na consulta de horarios livres.
    """
    cliente = db.query(Clientes).filter(Clientes.id == cliente_id).first()
    if cliente is None or cliente.ativo != 1:
        raise ClienteNaoEncontrado(f"Cliente {cliente_id} nao encontrado ou inativo.")

    servico = db.query(Servicos).filter(Servicos.id == servico_id).first()
    if servico is None or servico.ativo != 1:
        raise ServicoNaoEncontrado(f"Servico {servico_id} nao encontrado ou inativo.")

    pet = db.query(Pets).filter(Pets.id == pet_id).first()
    if pet is None or pet.ativo != 1 or pet.cliente_id != cliente_id:
        raise PetNaoPertenceAoCliente("O pet informado nao pertence a este cliente.")

    slot_minutos, antecedencia_horas, janela_max_dias = ler_configuracoes(db)
    if not _data_dentro_da_janela(inicio.date(), agora, janela_max_dias):
        raise ForaDaJanelaDeAgendamento(
            f"A data {inicio.date().isoformat()} esta fora da janela maxima de {janela_max_dias} dias."
        )
    if inicio < agora + timedelta(hours=antecedencia_horas):
        raise ForaDaJanelaDeAgendamento(
            f"O inicio precisa ser pelo menos {antecedencia_horas}h depois de agora."
        )

    profissionais = (
        db.query(Profissionais)
        .join(ProfissionalServicos, ProfissionalServicos.profissional_id == Profissionais.id)
        .filter(ProfissionalServicos.servico_id == servico_id, Profissionais.ativo == 1)
        .order_by(Profissionais.id)
        .all()
    )
    # Guardamos os ids como int puro ANTES do loop: o rollback expira os objetos da sessao
    candidatos: list[int] = []
    for profissional in profissionais:
        horarios = _horarios_livres_do_profissional(
            db, profissional.id, servico.duracao_min, inicio.date(), agora, slot_minutos, antecedencia_horas
        )
        if inicio in horarios:
            candidatos.append(profissional.id)
    if not candidatos:
        raise HorarioIndisponivel(
            f"Nenhum profissional disponivel em {inicio.strftime(FORMATO_DATA_HORA)}."
        )

    n_blocos = math.ceil(servico.duracao_min / slot_minutos)
    fim = inicio + timedelta(minutes=servico.duracao_min)
    for profissional_id in candidatos:
        try:
            agendamento = Agendamentos(
                cliente_id=cliente_id,
                pet_id=pet_id,
                servico_id=servico_id,
                profissional_id=profissional_id,
                data_hora_inicio=inicio.strftime(FORMATO_DATA_HORA),
                data_hora_fim=fim.strftime(FORMATO_DATA_HORA),
                status="agendado",
                origem=origem,
                observacoes=observacoes,
            )
            db.add(agendamento)
            db.flush()  # gera o id do agendamento
            for i in range(n_blocos):
                slot = inicio + timedelta(minutes=slot_minutos * i)
                db.add(
                    AgendaSlots(
                        agendamento_id=agendamento.id,
                        profissional_id=profissional_id,
                        slot_inicio=slot.strftime(FORMATO_DATA_HORA),
                    )
                )
            db.commit()
            return AgendamentoCriado.model_validate(agendamento)
        except IntegrityError:
            # o UNIQUE (profissional_id, slot_inicio) barrou: rollback e proximo candidato
            db.rollback()
    raise HorarioIndisponivel(
        f"Nenhum profissional disponivel em {inicio.strftime(FORMATO_DATA_HORA)}."
    )


def cancelar_agendamento(
    db: Session,
    agendamento_id: int,
    cliente_id: int | None = None,
) -> AgendamentoCriado:
    """
    Cancela um agendamento. Os slots voltam a ficar livres pelo TRIGGER do
    schema (trg_agendamento_libera_slots): nao apagamos agenda_slots no codigo.
    Se cliente_id e informado e nao e o dono, levantamos AgendamentoNaoEncontrado
    para nao revelar que o agendamento existe.
    """
    agendamento = db.query(Agendamentos).filter(Agendamentos.id == agendamento_id).first()
    if agendamento is None or (cliente_id is not None and agendamento.cliente_id != cliente_id):
        raise AgendamentoNaoEncontrado("Agendamento nao encontrado.")
    if agendamento.status == "cancelado":
        raise AgendamentoJaCancelado()
    if agendamento.status in ("concluido", "faltou"):
        raise AgendamentoNaoCancelavel(
            f"Agendamento com status '{agendamento.status}' nao pode ser cancelado."
        )
    agendamento.status = "cancelado"
    db.commit()
    return AgendamentoCriado.model_validate(agendamento)


# Transicoes de status permitidas (cancelar so pelo cancelar_agendamento)
TRANSICOES_PERMITIDAS: dict[str, set[str]] = {
    "agendado": {"confirmado", "concluido", "faltou"},
    "confirmado": {"concluido", "faltou"},
}


def atualizar_status_agendamento(db: Session, agendamento_id: int, novo_status: str) -> Agendamentos:
    """
    Muda o status do agendamento seguindo as transicoes permitidas
    (agendado->confirmado/concluido/faltou; confirmado->concluido/faltou).
    Qualquer outra -> TransicaoInvalida. Inexistente -> AgendamentoNaoEncontrado.
    """
    agendamento = db.query(Agendamentos).filter(Agendamentos.id == agendamento_id).first()
    if agendamento is None:
        raise AgendamentoNaoEncontrado(f"Agendamento {agendamento_id} nao encontrado.")
    permitidas = TRANSICOES_PERMITIDAS.get(agendamento.status, set())
    if novo_status not in permitidas:
        raise TransicaoInvalida(
            f"Nao e possivel ir de '{agendamento.status}' para '{novo_status}'."
        )
    agendamento.status = novo_status
    db.commit()
    return agendamento


def _consulta_detalhe(db: Session):
    """Query base do agendamento com JOIN nos nomes (cliente, pet, servico, profissional)"""
    return (
        db.query(
            Agendamentos,
            Clientes.nome.label("cliente_nome"),
            Pets.nome.label("pet_nome"),
            Servicos.nome.label("servico_nome"),
            Profissionais.nome.label("profissional_nome"),
        )
        .join(Clientes, Agendamentos.cliente_id == Clientes.id)
        .join(Pets, Agendamentos.pet_id == Pets.id)
        .join(Servicos, Agendamentos.servico_id == Servicos.id)
        .join(Profissionais, Agendamentos.profissional_id == Profissionais.id)
    )


def _para_detalhe(linha) -> AgendamentoDetalhe:
    """Converte uma linha da _consulta_detalhe em AgendamentoDetalhe"""
    ag, cliente_nome, pet_nome, servico_nome, profissional_nome = linha
    return AgendamentoDetalhe(
        id=ag.id,
        cliente_id=ag.cliente_id,
        cliente_nome=cliente_nome,
        pet_id=ag.pet_id,
        pet_nome=pet_nome,
        servico_id=ag.servico_id,
        servico_nome=servico_nome,
        profissional_id=ag.profissional_id,
        profissional_nome=profissional_nome,
        data_hora_inicio=ag.data_hora_inicio,
        data_hora_fim=ag.data_hora_fim,
        status=ag.status,
        origem=ag.origem,
        observacoes=ag.observacoes,
    )


def obter_agendamento_detalhe(db: Session, agendamento_id: int) -> AgendamentoDetalhe:
    """Detalhe do agendamento com nomes; inexistente -> AgendamentoNaoEncontrado"""
    linha = _consulta_detalhe(db).filter(Agendamentos.id == agendamento_id).first()
    if linha is None:
        raise AgendamentoNaoEncontrado(f"Agendamento {agendamento_id} nao encontrado.")
    return _para_detalhe(linha)


def listar_agendamentos(
    db: Session,
    data: date | None = None,
    profissional_id: int | None = None,
    status: str | None = None,
    limite: int = 100,
) -> list[AgendamentoDetalhe]:
    """
    Lista agendamentos com nomes, ordenado por data_hora_inicio.
    Filtros opcionais: data, profissional_id e status. Limite maximo 100.
    """
    query = _consulta_detalhe(db)
    if data is not None:
        inicio_dia = datetime.combine(data, time.min).strftime(FORMATO_DATA_HORA)
        fim_dia = (datetime.combine(data, time.min) + timedelta(days=1)).strftime(FORMATO_DATA_HORA)
        query = query.filter(
            Agendamentos.data_hora_inicio >= inicio_dia,
            Agendamentos.data_hora_inicio < fim_dia,
        )
    if profissional_id is not None:
        query = query.filter(Agendamentos.profissional_id == profissional_id)
    if status is not None:
        query = query.filter(Agendamentos.status == status)
    linhas = query.order_by(Agendamentos.data_hora_inicio).limit(max(1, min(limite, 100))).all()
    return [_para_detalhe(linha) for linha in linhas]


def listar_proximos_do_cliente(db: Session, cliente_id: int, agora: datetime, limite: int = 10) -> list[AgendamentoDetalhe]:
    """
    Agendamentos futuros do cliente que ainda valem (agendado ou confirmado),
    do mais proximo para o mais distante. Usado pelo bot em "meus agendamentos".
    """
    linhas = (
        _consulta_detalhe(db)
        .filter(
            Agendamentos.cliente_id == cliente_id,
            Agendamentos.status.in_(("agendado", "confirmado")),
            Agendamentos.data_hora_inicio >= agora.strftime(FORMATO_DATA_HORA),
        )
        .order_by(Agendamentos.data_hora_inicio)
        .limit(limite)
        .all()
    )
    return [_para_detalhe(linha) for linha in linhas]
