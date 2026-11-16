"""
Configuracoes do VetFlow - lidas do .env
Este arquivo carrega todas as configuracoes necessarias para o funcionamento do sistema.
"""

from pydantic_settings import BaseSettings
from pydantic import Field, ConfigDict


class Config(BaseSettings):
    """Configuracoes principais do VetFlow"""
    
    # Banco de dados
    database_url: str = Field(
        default="sqlite:///./vetflow.db",
        description="Caminho para o banco de dados SQLite"
    )
    
    # Webhook: o app nao sobe se WEBHOOK_TOKEN faltar ou for curto (o BaseSettings
    # ja valida o padrao; validate_default=True fica so para deixar isso explicito)
    webhook_token: str = Field(
        default="",
        min_length=24,
        validate_default=True,
        description="Token para validar requisicoes do webhook (minimo 24 caracteres)"
    )
    
    # Evolution API (WhatsApp)
    evolution_api_url: str = Field(
        default="http://localhost:3000",
        description="URL da Evolution API"
    )
    evolution_api_key: str = Field(
        default="",
        description="API Key da Evolution API"
    )
    evolution_instancia_nome: str = Field(
        default="vetflow",
        description="Nome da instância do WhatsApp"
    )
    
    # LLM (IA)
    llm_provedor: str = Field(
        default="ollama",
        description="Provedor do LLM: 'ollama' ou 'api'"
    )
    llm_modelo: str = Field(
        default="mistral-small-latest",
        description="Modelo do LLM"
    )
    mistral_api_key: str = Field(
        default="",
        description="API Key do Mistral"
    )
    # Rotina diaria da recompra (APScheduler dentro do app)
    agendador_ativo: bool = Field(
        default=True,
        description="Liga a rotina diaria de lembretes de recompra"
    )
    agendador_hora: int = Field(
        default=12, ge=0, le=23,
        description="Hora do dia em que a rotina de recompra roda"
    )
    llm_url: str = Field(
        default="https://api.mistral.ai/v1",
        description="URL base da API de chat no formato OpenAI (Mistral; Ollama: http://localhost:11434/v1)"
    )
    cep_api_url: str = Field(
        default="https://brasilapi.com.br/api/cep/v1",
        description="Consulta de CEP (BrasilAPI); o CEP vai no fim da URL"
    )

    # JWT (login do painel): se JWT_SEGREDO estiver vazio, o app nem sobe
    jwt_segredo: str = Field(
        default="",
        min_length=32,
        description="Segredo para assinar os tokens JWT (minimo 32 caracteres; nunca commitar o valor real)"
    )
    jwt_expira_minutos: int = Field(
        default=480,
        description="Tempo de vida do token JWT em minutos"
    )
    
    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid"
    )


# Instancia global das configuracoes
config = Config()
