"""
Schemas (Pydantic v2) de entrada e saida da API do VetFlow.
Toda entrada e validada por aqui, inclusive a que vem do LLM.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Textos obrigatorios nao podem ser vazios (strip + tamanho minimo)
TextoObrigatorio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# UF: exatamente 2 letras maiusculas
Uf = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z]{2}$")]
# Data no formato 'YYYY-MM-DD'
Data = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
# Hora no formato 'HH:MM' (o formato e so o padrao; a validade 00-23/00-59 e conferida no validador)
Hora = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{2}:\d{2}$")]
# Data e hora sem segundos, no formato do banco: 'YYYY-MM-DD HH:MM'
DataHora = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")]


def validar_hora_real(valor: str) -> str:
    """Recusa horas impossiveis como '25:00' ou '08:75' (o pattern so garante o formato)"""
    horas, minutos = valor.split(":")
    if not (0 <= int(horas) <= 23 and 0 <= int(minutos) <= 59):
        raise ValueError(f"Hora invalida: {valor}")
    return valor


def validar_data_hora_real(valor: str) -> str:
    """Recusa datas impossiveis como '2026-13-40 99:99' (o pattern so garante o formato)"""
    from datetime import datetime

    try:
        datetime.strptime(valor, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(f"Data/hora invalida: {valor}")
    return valor


class HorarioLivre(BaseModel):
    """Um horario de inicio livre e os profissionais que podem atender nele"""

    inicio: str = Field(
        pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$",
        description="Data e hora do inicio no formato 'YYYY-MM-DD HH:MM'",
    )
    profissional_ids: list[int] = Field(
        description="IDs dos profissionais disponiveis nesse horario"
    )


class AgendamentoCriado(BaseModel):
    """Dados de um agendamento gravado, devolvidos pelos servicos da agenda"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    pet_id: int
    servico_id: int
    profissional_id: int
    data_hora_inicio: str  # 'YYYY-MM-DD HH:MM'
    data_hora_fim: str     # 'YYYY-MM-DD HH:MM'
    status: str


class LoginSaida(BaseModel):
    """Resposta do login: o token JWT e o tipo do token (sempre 'bearer')"""

    access_token: str
    token_type: str = "bearer"


class UsuarioSaida(BaseModel):
    """Dados publicos do usuario logado; nunca incluir senha_hash aqui"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    email: str
    papel: str


class ClienteEntrada(BaseModel):
    """Criacao de cliente (tutor). CPF nao e aceito de proposito (LGPD): extra='forbid' recusa o campo"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    telefone: TextoObrigatorio
    email: str | None = None
    consentimento: bool  # obrigatorio na criacao; a data/hora e gravada no banco


class ClienteAtualizacao(BaseModel):
    """Atualizacao de cliente: sem telefone e sem consentimento; nome nao aceita null"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    email: str | None = None
    aceita_lembretes: bool | None = None

    @field_validator("nome")
    @classmethod
    def nome_nao_aceita_null(cls, valor: str | None) -> str | None:
        """Omitir o campo e permitido, mas enviar null nao"""
        if valor is None:
            raise ValueError("nome nao pode ser null; omita o campo para nao alterar")
        return valor


class ClienteSaida(BaseModel):
    """Cliente como sai da API; nunca incluir cpf"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    telefone: str
    email: str | None
    aceita_lembretes: bool
    consentimento_lgpd_em: str | None
    ativo: bool
    criado_em: str


class EnderecoEntrada(BaseModel):
    """Criacao de endereco do cliente"""

    model_config = ConfigDict(extra="forbid")

    apelido: str | None = None
    cep: str | None = None
    rua: TextoObrigatorio
    numero: TextoObrigatorio
    complemento: str | None = None
    bairro: str | None = None
    cidade: TextoObrigatorio
    uf: Uf  # exatamente 2 letras maiusculas
    referencia: str | None = None


class EnderecoAtualizacao(BaseModel):
    """Atualizacao de endereco: todos os campos opcionais"""

    model_config = ConfigDict(extra="forbid")

    apelido: str | None = None
    cep: str | None = None
    rua: TextoObrigatorio | None = None
    numero: TextoObrigatorio | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: TextoObrigatorio | None = None
    uf: Uf | None = None
    referencia: str | None = None


class EnderecoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    apelido: str | None
    cep: str | None
    rua: str
    numero: str
    complemento: str | None
    bairro: str | None
    cidade: str
    uf: str
    referencia: str | None
    padrao: bool


class PetEntrada(BaseModel):
    """Criacao de pet do cliente"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    especie: Literal["cao", "gato", "outro"]
    raca: str | None = None
    porte: Literal["pequeno", "medio", "grande"] | None = None
    data_nascimento: Data | None = None  # 'YYYY-MM-DD'
    observacoes: str | None = None


class PetAtualizacao(BaseModel):
    """Atualizacao de pet: todos os campos opcionais, mas nome nao aceita null"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    especie: Literal["cao", "gato", "outro"] | None = None
    raca: str | None = None
    porte: Literal["pequeno", "medio", "grande"] | None = None
    data_nascimento: Data | None = None
    observacoes: str | None = None

    @field_validator("nome")
    @classmethod
    def nome_nao_aceita_null(cls, valor: str | None) -> str | None:
        """Omitir o campo e permitido, mas enviar null nao"""
        if valor is None:
            raise ValueError("nome nao pode ser null; omita o campo para nao alterar")
        return valor


class PetSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    nome: str
    especie: str
    raca: str | None
    porte: str | None
    data_nascimento: str | None
    observacoes: str | None
    ativo: bool


class ServicoEntrada(BaseModel):
    """Criacao de servico do catalogo"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    categoria: Literal["consulta", "estetica"]
    duracao_min: int = Field(gt=0)        # qualquer inteiro positivo (a agenda usa ceil)
    preco_centavos: int = Field(ge=0)      # em centavos, nunca REAL


class ServicoAtualizacao(BaseModel):
    """Atualizacao de servico; nome nao aceita null (omita o campo para nao alterar)"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    categoria: Literal["consulta", "estetica"] | None = None
    duracao_min: int | None = Field(default=None, gt=0)
    preco_centavos: int | None = Field(default=None, ge=0)

    @field_validator("nome")
    @classmethod
    def nome_nao_aceita_null(cls, valor: str | None) -> str | None:
        if valor is None:
            raise ValueError("nome nao pode ser null; omita o campo para nao alterar")
        return valor


class ServicoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    categoria: str
    duracao_min: int
    preco_centavos: int
    ativo: bool


class ProfissionalEntrada(BaseModel):
    """Criacao de profissional (usuario_id nao e mexido nesta etapa)"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    tipo: Literal["veterinario", "esteticista"]


class ProfissionalAtualizacao(BaseModel):
    """Atualizacao de profissional; nome nao aceita null"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    tipo: Literal["veterinario", "esteticista"] | None = None

    @field_validator("nome")
    @classmethod
    def nome_nao_aceita_null(cls, valor: str | None) -> str | None:
        if valor is None:
            raise ValueError("nome nao pode ser null; omita o campo para nao alterar")
        return valor


class ProfissionalSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    tipo: str
    usuario_id: int | None
    ativo: bool


class VinculoEntrada(BaseModel):
    """Body do POST de vinculo: so o servico_id"""

    model_config = ConfigDict(extra="forbid")

    servico_id: int


class VinculoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    profissional_id: int
    servico_id: int


class ExpedienteEntrada(BaseModel):
    """Trecho de expediente semanal; o alinhamento ao slot_minutos e validado no servico (le o banco)"""

    model_config = ConfigDict(extra="forbid")

    dia_semana: int = Field(ge=0, le=6)  # 0 = segunda ... 6 = domingo
    hora_inicio: Hora
    hora_fim: Hora

    @field_validator("hora_inicio", "hora_fim")
    @classmethod
    def hora_real(cls, valor: str) -> str:
        return validar_hora_real(valor)


class ExpedienteSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profissional_id: int
    dia_semana: int
    hora_inicio: str
    hora_fim: str


class BloqueioEntrada(BaseModel):
    """Bloqueio de horario; profissional_id None = loja inteira"""

    model_config = ConfigDict(extra="forbid")

    profissional_id: int | None = None
    data_hora_inicio: DataHora
    data_hora_fim: DataHora
    motivo: str | None = None

    @field_validator("data_hora_inicio", "data_hora_fim")
    @classmethod
    def data_hora_real(cls, valor: str) -> str:
        return validar_data_hora_real(valor)


class BloqueioSaida(BaseModel):
    """Bloqueio como sai da API; agendamentos_afetados so e preenchido na criacao"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    profissional_id: int | None
    data_hora_inicio: str
    data_hora_fim: str
    motivo: str | None
    agendamentos_afetados: list[int] = []


class AgendamentoEntrada(BaseModel):
    """Criacao de agendamento pelo painel; inicio sem fuso e sem segundos"""

    model_config = ConfigDict(extra="forbid")

    cliente_id: int
    pet_id: int
    servico_id: int
    inicio: datetime
    observacoes: str | None = None

    @field_validator("inicio")
    @classmethod
    def inicio_sem_fuso_e_sem_segundos(cls, valor: datetime) -> datetime:
        if valor.tzinfo is not None:
            raise ValueError("inicio nao pode ter fuso (tzinfo)")
        if valor.second != 0 or valor.microsecond != 0:
            raise ValueError("inicio deve ser sem segundos (ex.: 2026-01-05 09:00)")
        return valor


class MudarStatusEntrada(BaseModel):
    """Novo status do agendamento; 'cancelado' nao entra aqui (so pelo servico de cancelamento)"""

    model_config = ConfigDict(extra="forbid")

    status: Literal["confirmado", "concluido", "faltou"]


class AgendamentoDetalhe(BaseModel):
    """Agendamento como sai da API do painel, com os nomes (JOIN) alem dos ids"""

    id: int
    cliente_id: int
    cliente_nome: str
    pet_id: int
    pet_nome: str
    servico_id: int
    servico_nome: str
    profissional_id: int
    profissional_nome: str
    data_hora_inicio: str  # 'YYYY-MM-DD HH:MM'
    data_hora_fim: str     # 'YYYY-MM-DD HH:MM'
    status: str
    origem: str
    observacoes: str | None


# ---------------- loja: produtos, pedidos, recorrencias, relatorios (Etapa 6) ----------------

CategoriaProduto = Literal["racao", "areia", "higiene", "outro"]
StatusPedido = Literal["pendente", "confirmado", "separando", "pronto", "entregue", "cancelado"]


class ProdutoEntrada(BaseModel):
    """Criacao de produto da loja"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    categoria: CategoriaProduto
    unidade: str | None = None             # "15 kg", "sache 85 g"
    preco_centavos: int = Field(ge=0)
    estoque: int = Field(default=0, ge=0)


class ProdutoAtualizacao(BaseModel):
    """Atualizacao de produto (inclusive ajuste de estoque); nome nao aceita null"""

    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    categoria: CategoriaProduto | None = None
    unidade: str | None = None
    preco_centavos: int | None = Field(default=None, ge=0)
    estoque: int | None = Field(default=None, ge=0)

    @field_validator("nome", "categoria", "preco_centavos", "estoque")
    @classmethod
    def nao_aceita_null(cls, valor):
        if valor is None:
            raise ValueError("Campo nao aceita null.")
        return valor


class ProdutoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    categoria: str
    unidade: str | None
    preco_centavos: int
    estoque: int
    ativo: bool


class ItemPedidoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    produto_id: int
    quantidade: int = Field(gt=0, le=99)


class PedidoEntrada(BaseModel):
    """Pedido feito pelo painel (a origem e fixa 'painel')"""

    model_config = ConfigDict(extra="forbid")

    cliente_id: int
    itens: list[ItemPedidoEntrada] = Field(min_length=1)
    entrega_tipo: Literal["entrega", "retirada"]
    endereco_id: int | None = None
    observacoes: str | None = None


class MudarStatusPedidoEntrada(BaseModel):
    """Proximo status do pedido; 'cancelado' so pela rota de cancelar"""

    model_config = ConfigDict(extra="forbid")

    status: Literal["confirmado", "separando", "pronto", "entregue"]


class ItemPedidoSaida(BaseModel):
    produto_id: int
    produto_nome: str
    quantidade: int
    preco_unit_centavos: int


class PedidoDetalhe(BaseModel):
    """Pedido com nomes e itens, como sai para o painel"""

    id: int
    cliente_id: int
    cliente_nome: str
    recorrencia_id: int | None
    entrega_tipo: str
    endereco: str | None        # texto curto do endereco (so no painel, nunca em log)
    status: str
    origem: str
    total_centavos: int
    observacoes: str | None
    criado_em: str
    atualizado_em: str
    itens: list[ItemPedidoSaida]


class RecorrenciaDetalhe(BaseModel):
    """Recompra recorrente com nomes, como sai para o painel e para o bot"""

    id: int
    cliente_id: int
    cliente_nome: str
    pet_nome: str | None
    produto_id: int
    produto_nome: str
    produto_unidade: str | None
    preco_unit_centavos: int
    quantidade: int
    intervalo_dias: int
    proxima_data: str
    entrega_tipo: str
    endereco_id: int | None
    ativa: bool


class VendaPorProduto(BaseModel):
    produto_nome: str
    quantidade: int
    total_centavos: int


class VendaPorDia(BaseModel):
    dia: str  # 'YYYY-MM-DD'
    total_centavos: int


class RelatorioVendas(BaseModel):
    """Vendas no periodo (pedidos cancelados ficam de fora)"""

    inicio: str
    fim: str
    total_centavos: int
    pedidos: int
    ticket_medio_centavos: int
    por_produto: list[VendaPorProduto]
    por_dia: list[VendaPorDia]


StatusAgendamento = Literal["agendado", "confirmado", "concluido", "cancelado", "faltou"]


class AgendamentosPorStatus(BaseModel):
    status: StatusAgendamento
    quantidade: int


class AgendamentosPorServico(BaseModel):
    servico_nome: str
    quantidade: int


class AgendamentosPorDia(BaseModel):
    dia: str  # 'YYYY-MM-DD'
    quantidade: int


class AgendamentosPorDiaSemana(BaseModel):
    dia_semana: int  # 0 = segunda ... 6 = domingo
    quantidade: int


class AgendamentosPorHora(BaseModel):
    hora: int  # 0 a 23
    quantidade: int


class RelatorioAgendamentos(BaseModel):
    """Agendamentos no periodo (inicio e fim inclusive), com filtros opcionais de status e servico"""

    inicio: str
    fim: str
    total: int
    por_status: list[AgendamentosPorStatus]
    por_servico: list[AgendamentosPorServico]
    por_dia: list[AgendamentosPorDia]
    por_dia_semana: list[AgendamentosPorDiaSemana]
    por_hora: list[AgendamentosPorHora]


class ResumoPainel(BaseModel):
    """Numeros do topo do painel"""

    agendamentos_hoje: int
    pedidos_abertos: int
    recorrencias_vencidas: int
    vendas_mes_centavos: int
    produtos_estoque_baixo: int
    atendimentos_aguardando: int


class AtendimentoAguardando(BaseModel):
    """Conversa do WhatsApp esperando um atendente (transbordo)"""

    conversa_id: int
    cliente_id: int | None
    cliente_nome: str | None
    telefone: str
    desde: str            # 'AAAA-MM-DD HH:MM' em que o tutor pediu
    volta_ao_bot_em: str  # quando o bot volta sozinho, se ninguem devolver antes


class ResultadoLembretes(BaseModel):
    """O que a rotina de recompra fez numa rodada"""

    enviados: int
    pulados: int
    falhas: int
