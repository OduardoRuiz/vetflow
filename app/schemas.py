"""
Schemas (Pydantic v2) de entrada e saida da API do VetFlow.
Toda entrada e validada por aqui, inclusive a que vem do LLM.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Textos obrigatorios nao podem ser vazios (strip + tamanho minimo)
TextoObrigatorio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# UF: exatamente 2 letras maiusculas
Uf = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z]{2}$")]
# Data no formato 'YYYY-MM-DD'
Data = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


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
