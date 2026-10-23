# VetFlow

Assistente de WhatsApp com IA para clinicas veterinarias e pet shops.

## Requisitos

- Python 3.12

## Como rodar o servidor

```bash
# Criar ambiente virtual
python -m venv .venv

# Ativar ambiente virtual (Windows)
.venv\Scripts\activate

# Ativar ambiente virtual (Linux/Mac)
source .venv/bin/activate

# Instalar dependencias
pip install -r requirements.txt

# Inicializar o banco de dados
python -c "from app.init_db import init_db; init_db()"

# Rodar o servidor
uvicorn app.main:app --reload
```

## Acessar a aplicacao

- Servidor: http://localhost:8000
- Documentacao (Swagger): http://localhost:8000/docs
- Documentacao (ReDoc): http://localhost:8000/redoc

## Estrutura do projeto

```
app/
  main.py          # FastAPI e rotas
  config.py        # Configuracoes do .env
  db.py            # Conexao com SQLite
  models.py        # Modelos do banco
  erros.py         # Excecoes de negocio
  init_db.py       # Inicializacao do banco
  servicos/        # Regras de negocio
  rotas/           # Endpoints HTTP
  whatsapp/        # Webhook e WhatsApp
  ia/              # Ferramentas e agente de IA
static/            # Painel (HTML/JS)
tests/            # Testes
```
