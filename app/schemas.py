"""
Schemas (Pydantic v2) de entrada e saida da API do VetFlow.
Toda entrada e validada por aqui, inclusive a que vem do LLM.
"""

from pydantic import BaseModel, ConfigDict, Field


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
