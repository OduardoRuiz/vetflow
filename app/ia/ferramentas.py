"""
Ferramentas (tools) que o LLM pode pedir. Cada uma valida os argumentos com
Pydantic (extra="forbid": o LLM nunca manda cliente_id) e chama os MESMOS
servicos do painel. Devolve sempre um dicionario {"ok": bool, ...}.

O LLM fala por NOMES ("banho", "Thor") e por data/hora, nunca por ids: os
resultados das ferramentas nao ficam no historico entre mensagens, entao um
id "lembrado" pelo modelo seria um chute. Quem transforma nome em id e o
codigo (servicos/nomes.py).

Leitura (rodam na hora): listar_servicos, listar_pets, ver_horarios_livres,
meus_agendamentos, informacoes_clinica.
Acao (gravam): agendar, cancelar_agendamento, cadastrar_pet. As ferramentas
da loja (produtos, pedidos, recompra, endereco) ficam em ferramentas_loja.py
e entram nas mesmas listas FERRAMENTAS e DEFINICOES. As de acao NAO gravam
aqui: devolvem a acao pendente (com os ids resolvidos pelo codigo) e um
resumo montado pelo codigo; so depois do "sim" executar_acao() grava.
"""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import Field, ValidationError

from app.constantes import FORMATO_DATA_HORA
from app.erros import AgendamentoNaoEncontrado, ErroDeNegocio, HorarioIndisponivel, NomeAmbiguo, PetJaCadastrado
from app.ia import ferramentas_loja
from app.ia.comum import (  # noqa: F401  (reexportados: agente e testes importam daqui)
    DIAS_SEMANA,
    PEDIDO_SIM_NAO,
    ArgsBase,
    Contexto,
    formatar_quando,
    formatar_reais,
)
from app.schemas import PetEntrada
from app.servicos import agenda, clinica, pets, servicos_catalogo
from app.servicos.nomes import normalizar_nome

PORTES = {"pequeno": "pequeno", "medio": "médio", "grande": "grande"}
ESPECIES = {"cao": "cão", "gato": "gato", "outro": "outro"}
PADRAO_DATA_HORA = r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$"  # 'YYYY-MM-DD HH:MM'
PALAVRAS_DE_ESPECIE = {"cao", "caes", "cachorro", "cachorra", "cadela", "gato", "gata", "outro", "outra",
                       "pet", "animal", "bicho"}  # nunca valem como NOME de pet (ja normalizadas)
# como o tutor pode ter escrito o porte (texto sem acento e em minusculas); "grand" aceita o erro "Grand"
PADROES_PORTE = {"pequeno": r"\b(peque|mini)", "medio": r"\bmedi[oa]\b", "grande": r"\bgrand"}
# como o tutor escreve a especie (sem acento, minusculas); "outro" nao tem como conferir
PADROES_ESPECIE = {"cao": r"\b(cao|caes|cachorr|cadel|dog)", "gato": r"\b(gat|felin)"}
# hora ESCRITA com marca: "13h", "13hs", "15h45", "10 horas", "10:30" (so a ultima mensagem do tutor conta)
PADRAO_HORA_ESCRITA = r"(?<!\d)(\d{1,2})\s*(?:h|hs|hr|hrs|horas?)(?![a-z])|(?<!\d)(\d{1,2}):\d{2}"
PERGUNTA_APOS_PET = "Quer agendar algum serviço?"  # fim do texto de "pet cadastrado" (conversa.py conta com ele)

# ---------- argumentos que o LLM pode mandar (so nomes e datas) ----------

_Args = ArgsBase


class ArgsVazio(_Args):
    pass


class ArgsHorarios(_Args):
    servico: str = Field(min_length=1, max_length=60)
    data: date  # 'YYYY-MM-DD'


class ArgsAgendar(_Args):
    servico: str = Field(min_length=1, max_length=60)
    pet: str | None = Field(default=None, max_length=40)  # sem nome: so vale se o tutor tem 1 pet
    inicio: str = Field(pattern=PADRAO_DATA_HORA)


class ArgsCancelar(_Args):
    inicio: str = Field(pattern=PADRAO_DATA_HORA)  # data/hora do agendamento a cancelar
    pet: str | None = Field(default=None, max_length=40)  # desempata se houver 2 no mesmo horario


class ArgsCadastrarPet(_Args):
    nome: str = Field(min_length=1, max_length=40)
    especie: Literal["cao", "gato", "outro"]
    porte: Literal["pequeno", "medio", "grande"] | None = None


# ---------- o que fica guardado na acao pendente (ids resolvidos pelo CODIGO) ----------

class PendenteAgendar(_Args):
    servico_id: int
    pet_id: int
    inicio: str = Field(pattern=PADRAO_DATA_HORA)


class PendenteCancelar(_Args):
    agendamento_id: int


# ---------- ferramentas de leitura ----------

def _listar_servicos(ctx: Contexto, args: ArgsVazio) -> dict:
    dados = [{"nome": s.nome, "duracao_min": s.duracao_min, "preco": formatar_reais(s.preco_centavos)}
             for s in servicos_catalogo.listar_servicos(ctx.db)]
    return {"ok": True, "dados": dados}


def _listar_pets(ctx: Contexto, args: ArgsVazio) -> dict:
    dados = [{"nome": p.nome, "especie": ESPECIES.get(p.especie, p.especie),
              "porte": PORTES.get(p.porte, p.porte)}
             for p in pets.listar_pets(ctx.db, ctx.cliente_id)]
    if not dados:
        return {"ok": True, "dados": [], "mensagem": "O tutor ainda nao tem pets cadastrados."}
    return {"ok": True, "dados": dados}


def _ver_horarios_livres(ctx: Contexto, args: ArgsHorarios) -> dict:
    servico = servicos_catalogo.buscar_servico_por_nome(ctx.db, args.servico)
    livres = agenda.listar_horarios_livres(ctx.db, servico.id, args.data, ctx.agora)
    horarios = [h.inicio[-5:] for h in livres]  # so 'HH:MM'
    resposta = {"ok": True, "servico": servico.nome, "data": args.data.isoformat(), "horarios": horarios}
    if not horarios:
        resposta["mensagem"] = "Nenhum horario livre nessa data (fora do expediente, da antecedencia minima ou da janela)."
    return resposta


def _meus_agendamentos(ctx: Contexto, args: ArgsVazio) -> dict:
    dados = [{"servico": a.servico_nome, "pet": a.pet_nome, "inicio": a.data_hora_inicio,
              "quando": formatar_quando(a.data_hora_inicio), "status": a.status}
             for a in agenda.listar_proximos_do_cliente(ctx.db, ctx.cliente_id, ctx.agora)]
    if not dados:
        return {"ok": True, "dados": [], "mensagem": "O tutor nao tem agendamentos futuros."}
    return {"ok": True, "dados": dados}


AVISO_SO_O_TEXTO = "Responda so com o que esta aqui. Se a resposta nao estiver, diga que nao tem essa informacao."


def _informacoes_clinica(ctx: Contexto, args: ArgsVazio) -> dict:
    return {"ok": True, "informacoes": clinica.ler_informacoes_clinica(), "mensagem": AVISO_SO_O_TEXTO}


# ---------- ferramentas de acao: so PREPARAM (resolvem nomes, validam e resumem) ----------

def horas_pedidas_pelo_tutor(ctx: Contexto) -> set[int]:
    """Horas que o tutor escreveu com marca (13h, 15h45, 10:30) na ULTIMA mensagem dele; vazio se nao escreveu."""
    ultima = normalizar_nome(ctx.textos_tutor.split("\n")[-1])
    return {int(a or b) for a, b in re.findall(PADRAO_HORA_ESCRITA, ultima)}


def _preparar_agendar(ctx: Contexto, args: ArgsAgendar) -> dict:
    servico = servicos_catalogo.buscar_servico_por_nome(ctx.db, args.servico)
    pet = pets.buscar_pet_por_nome(ctx.db, ctx.cliente_id, args.pet)
    inicio = datetime.strptime(args.inicio, FORMATO_DATA_HORA)
    livres = {h.inicio for h in agenda.listar_horarios_livres(ctx.db, servico.id, inicio.date(), ctx.agora)}
    if args.inicio not in livres:
        return {"ok": False, "mensagem": f"Esse horario nao esta livre para {servico.nome}. "
                                         "Consulte ver_horarios_livres e ofereca outro."}
    pedidas = horas_pedidas_pelo_tutor(ctx)
    if pedidas and inicio.hour not in pedidas:  # bug real: pediu 13h e a IA escolheu 14:00 sem avisar
        horas = " ou ".join(f"{h}h" for h in sorted(pedidas))
        return {"ok": False, "mensagem": f"O tutor pediu {horas}, mas voce escolheu {inicio:%H:%M}. Use o horario "
                                         "que ele pediu; se nao estiver livre, diga isso, ofereca os livres de "
                                         "ver_horarios_livres e pergunte qual prefere. Nao escolha por ele."}
    resumo = (
        "Confirma o agendamento?\n"
        f"• Serviço: {servico.nome}\n"
        f"• Pet: {pet.nome}\n"
        f"• Quando: {formatar_quando(args.inicio)}\n"
        f"• Valor: {formatar_reais(servico.preco_centavos)}\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    pendente = PendenteAgendar(servico_id=servico.id, pet_id=pet.id, inicio=args.inicio)
    return {"ok": True, "acao_pendente": {"acao": "agendar", "args": pendente.model_dump()}, "resumo": resumo}


def _preparar_cancelar(ctx: Contexto, args: ArgsCancelar) -> dict:
    proximos = agenda.listar_proximos_do_cliente(ctx.db, ctx.cliente_id, ctx.agora, limite=100)
    alvos = [a for a in proximos if a.data_hora_inicio == args.inicio]
    if args.pet:
        alvos = [a for a in alvos if normalizar_nome(a.pet_nome) == normalizar_nome(args.pet)]
    if not alvos:
        raise AgendamentoNaoEncontrado("Nenhum agendamento do tutor nesse horario. Consulte meus_agendamentos.")
    if len(alvos) > 1:
        raise NomeAmbiguo("Ha mais de um agendamento nesse horario. Pergunte de qual pet.")
    alvo = alvos[0]
    resumo = (
        "Confirma o cancelamento?\n"
        f"• {alvo.servico_nome} do(a) {alvo.pet_nome}\n"
        f"• {formatar_quando(alvo.data_hora_inicio)}\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    pendente = PendenteCancelar(agendamento_id=alvo.id)
    return {"ok": True, "acao_pendente": {"acao": "cancelar_agendamento", "args": pendente.model_dump()},
            "resumo": resumo}


def porte_dito_pelo_tutor(porte: str, ctx: Contexto) -> bool:
    """O tutor escreveu algo que indica este porte nas mensagens recentes? (a IA nao pode chutar o porte)"""
    return re.search(PADROES_PORTE[porte], normalizar_nome(ctx.textos_tutor)) is not None


def _preparar_cadastrar_pet(ctx: Contexto, args: ArgsCadastrarPet) -> dict:
    if normalizar_nome(args.nome) in PALAVRAS_DE_ESPECIE:  # bug real: tutor disse so "Cão" e virou o nome
        return {"ok": False, "mensagem": "O tutor ainda não disse o NOME do pet (só a espécie). "
                                         "Pergunte o nome dele em uma frase curta; não invente."}
    if pets.buscar_pet_ativo_com_nome(ctx.db, ctx.cliente_id, args.nome):  # bug real: o Zeca foi cadastrado 2 vezes
        return {"ok": False, "mensagem": f"O tutor JÁ tem o pet {args.nome} na lista. Não cadastre de novo: diga que "
                                         "ele já está na lista de pets (sem a palavra 'cadastrado') e siga com o "
                                         "pedido do tutor usando esse pet."}
    padrao_especie = PADROES_ESPECIE.get(args.especie)
    if padrao_especie and re.search(padrao_especie, normalizar_nome(ctx.textos_tutor)) is None:
        return {"ok": False, "mensagem": "O tutor ainda não disse a ESPÉCIE do pet (cão, gato ou outro). "
                                         "Pergunte em uma frase curta; não chute."}  # bug real: "Pro Luiz" virou cão
    if args.porte and not porte_dito_pelo_tutor(args.porte, ctx):  # bug real: a IA pos "médio" sem o tutor dizer
        args = args.model_copy(update={"porte": None})  # porte e opcional: fica "não informado" no resumo
    PetEntrada(nome=args.nome, especie=args.especie, porte=args.porte)  # mesma validacao do painel
    resumo = (
        "Confirma o cadastro do pet?\n"
        f"• Nome: {args.nome}\n"
        f"• Espécie: {ESPECIES[args.especie]}\n"
        f"• Porte: {PORTES[args.porte] if args.porte else 'não informado'}\n\n"
        f"{PEDIDO_SIM_NAO}"
    )
    return {"ok": True, "acao_pendente": {"acao": "cadastrar_pet", "args": args.model_dump()}, "resumo": resumo}


FERRAMENTAS = {
    "listar_servicos": (ArgsVazio, _listar_servicos),
    "listar_pets": (ArgsVazio, _listar_pets),
    "ver_horarios_livres": (ArgsHorarios, _ver_horarios_livres),
    "meus_agendamentos": (ArgsVazio, _meus_agendamentos),
    "informacoes_clinica": (ArgsVazio, _informacoes_clinica),
    "agendar": (ArgsAgendar, _preparar_agendar),
    "cancelar_agendamento": (ArgsCancelar, _preparar_cancelar),
    "cadastrar_pet": (ArgsCadastrarPet, _preparar_cadastrar_pet),
    **ferramentas_loja.FERRAMENTAS_LOJA,  # produtos, pedidos, recompra e endereco
}


def executar_ferramenta(nome: str, argumentos: dict, ctx: Contexto) -> dict:
    """Valida os argumentos e roda a ferramenta. Erros viram {"ok": False, "mensagem": ...}."""
    if nome not in FERRAMENTAS:
        return {"ok": False, "mensagem": f"Ferramenta desconhecida: {nome}"}
    modelo, funcao = FERRAMENTAS[nome]
    try:
        args = modelo.model_validate(argumentos)
    except ValidationError as erro:
        # So os nomes dos campos com problema (nunca os valores)
        campos = sorted({".".join(str(p) for p in e["loc"]) or "argumentos" for e in erro.errors()})
        return {"ok": False, "mensagem": f"Argumentos invalidos: {', '.join(campos)}"}
    try:
        return funcao(ctx, args)
    except ErroDeNegocio as erro:
        return {"ok": False, "mensagem": str(erro)}


# ---------- execucao depois do "sim" ----------

def executar_acao(pendente: dict, ctx: Contexto) -> str:
    """Grava a acao confirmada pelo tutor chamando o servico. Devolve o texto para o tutor."""
    acao = pendente.get("acao")
    if acao in ferramentas_loja.ACOES_LOJA:
        return ferramentas_loja.executar_acao_loja(pendente, ctx)
    try:
        if acao == "agendar":
            args = PendenteAgendar.model_validate(pendente.get("args"))
            criado = agenda.criar_agendamento(
                ctx.db, ctx.cliente_id, args.pet_id, args.servico_id,
                datetime.strptime(args.inicio, FORMATO_DATA_HORA), ctx.agora, origem="whatsapp",
            )
            return f"Agendado! ✅ {formatar_quando(criado.data_hora_inicio)}. Até lá! 🐾"
        if acao == "cancelar_agendamento":
            args = PendenteCancelar.model_validate(pendente.get("args"))
            agenda.cancelar_agendamento(ctx.db, args.agendamento_id, cliente_id=ctx.cliente_id)
            return "Agendamento cancelado. Se quiser marcar outro horário, é só falar 🙂"
        if acao == "cadastrar_pet":
            args = ArgsCadastrarPet.model_validate(pendente.get("args"))
            pet = pets.criar_pet(ctx.db, ctx.cliente_id,
                                 PetEntrada(nome=args.nome, especie=args.especie, porte=args.porte))
            return f"{pet.nome} cadastrado(a)! 🐾 {PERGUNTA_APOS_PET}"
    except ValidationError:
        return "Não consegui concluir esse pedido. Vamos tentar de novo?"
    except HorarioIndisponivel:
        return "Poxa, esse horário acabou de ser ocupado 😕 Quer que eu veja outros horários?"
    except PetJaCadastrado as erro:  # segunda confirmacao do mesmo cadastro: nao duplica e segue o fluxo
        return f"{erro.nome} já está cadastrado(a)! 🐾 {PERGUNTA_APOS_PET}"
    except ErroDeNegocio as erro:
        return f"Não consegui concluir: {erro}"
    return "Não consegui concluir esse pedido. Vamos tentar de novo?"


# ---------- definicoes enviadas ao LLM (formato OpenAI/Mistral) ----------

def _definicao(nome: str, descricao: str, propriedades: dict, obrigatorios: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": nome,
            "description": descricao,
            "parameters": {"type": "object", "properties": propriedades, "required": obrigatorios},
        },
    }


_SERVICO = {"type": "string", "description": "Nome do serviço como o tutor falou (ex.: banho, consulta)"}
_PET = {"type": "string", "description": "Nome do pet (pode omitir se o tutor tem um só)"}
_DATA_HORA = {"type": "string", "description": "YYYY-MM-DD HH:MM"}

DEFINICOES = [
    _definicao("listar_servicos", "Lista os serviços oferecidos, com duração e preço.", {}, []),
    _definicao("listar_pets", "Lista os pets cadastrados do tutor.", {}, []),
    _definicao(
        "ver_horarios_livres", "Horários livres de um serviço em uma data.",
        {"servico": _SERVICO, "data": {"type": "string", "description": "YYYY-MM-DD"}},
        ["servico", "data"],
    ),
    _definicao("meus_agendamentos", "Lista os próximos agendamentos do tutor.", {}, []),
    _definicao(
        "informacoes_clinica",
        "Informações da clínica: endereço, horário de funcionamento, contato, emergências, "
        "pagamento, entrega, estacionamento, acessibilidade e perguntas frequentes.",
        {}, [],
    ),
    _definicao(
        "agendar",
        "Propõe um agendamento. O sistema mostra o resumo e pede a confirmação ao tutor; não peça você.",
        {"servico": _SERVICO, "pet": _PET,
         "inicio": {"type": "string", "description": "YYYY-MM-DD HH:MM, um horário de ver_horarios_livres"}},
        ["servico", "inicio"],
    ),
    _definicao(
        "cancelar_agendamento",
        "Propõe cancelar um agendamento do tutor pela data/hora dele. O sistema pede a confirmação.",
        {"inicio": _DATA_HORA, "pet": _PET},
        ["inicio"],
    ),
    _definicao(
        "cadastrar_pet", "Propõe cadastrar um pet do tutor. O sistema pede a confirmação.",
        {"nome": {"type": "string"},
         "especie": {"type": "string", "enum": ["cao", "gato", "outro"]},
         "porte": {"type": "string", "enum": ["pequeno", "medio", "grande"]}},
        ["nome", "especie"],
    ),
    *ferramentas_loja.DEFINICOES_LOJA,
]
