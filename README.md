# VetFlow

Assistente de WhatsApp com IA para clínicas veterinárias e pet shops.
Projeto final do Senac (apresentação em 10/12/2026).

O tutor conversa pelo WhatsApp e o bot:
- cadastra o tutor (com consentimento LGPD) e os pets;
- mostra serviços, preços e horários livres; agenda e cancela;
- vende produtos da loja (ração, areia, higiene) com entrega ou retirada;
- cadastra o endereço de entrega pelo CEP (BrasilAPI);
- cria recompras automáticas e lembra o tutor na data (ele responde "sim" para pedir);
- respeita o opt-out: "parar" desliga os lembretes e "voltar" religa.

A equipe usa o **painel** (login com papéis `admin`, `atendente`, `veterinario`):
clientes, pets, catálogo, expediente, agenda, pedidos, produtos, recompras e relatório de vendas.

O bot **não recebe pagamentos**. Toda ação que grava (agendar, pedir, cancelar...)
só acontece depois de um "sim" do tutor.

## Como a IA é controlada

A IA só conversa e escolhe ferramentas; quem consulta, confere e grava é o código.
Como o modelo às vezes inventa dados, o código tem travas:

- a IA fala por nomes ("banho", "Thor") e data/hora, nunca por ids; o código descobre o id;
- os resumos de confirmação são montados pelo código, e só um "sim" grava;
- se a IA fingir uma ação ("Cancelado!") sem chamar a ferramenta, o texto é barrado;
- nome, porte, espécie, número do endereço e horário só valem se o tutor escreveu isso;
- pet com o mesmo nome do mesmo tutor não é cadastrado duas vezes;
- o endereço e o telefone nunca vão para a IA.

## Tecnologias

- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 + SQLite (WAL)
- APScheduler (lembretes de recompra, uma vez por dia)
- Evolution API v2 (Docker) como gateway do WhatsApp, via webhook
- LLM com tool calling no formato OpenAI (hoje Mistral `mistral-small-latest`;
  troca-se por `.env`, inclusive para Ollama local)
- Painel em HTML + JavaScript puro + Tailwind CSS v4
- pytest

## Como rodar (Windows)

```bash
# 1. Ambiente virtual e dependências
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. Configuração: copie o exemplo e preencha os valores
copy .env.example .env

# 3. Banco de dados (cria as tabelas a partir do schema.sql)
python -m app.init_db

# 4. Primeiro usuário admin do painel (a senha não aparece na tela)
python -m app.criar_admin

# 5. Servidor (1 worker só: cada processo teria o seu agendador)
python -m uvicorn app.main:app --reload
```

- Painel: http://localhost:8000/painel (a raiz `/` redireciona para lá)
- Documentação da API (Swagger): http://localhost:8000/docs

### Variáveis do `.env`

Veja os comentários em `.env.example`. As principais:

| Variável | Para quê |
|---|---|
| `DATABASE_URL` | Caminho do banco SQLite |
| `JWT_SEGREDO` | Assina o login do painel (32+ caracteres) |
| `WEBHOOK_TOKEN` | Token que a Evolution manda no webhook (24+ caracteres) |
| `EVOLUTION_API_URL`, `EVOLUTION_API_KEY`, `EVOLUTION_INSTANCIA_NOME` | Envio de mensagens pelo WhatsApp |
| `LLM_PROVEDOR`, `LLM_URL`, `LLM_MODELO`, `MISTRAL_API_KEY` | IA |
| `CEP_API_URL` | Consulta de CEP (BrasilAPI, sem chave) |
| `AGENDADOR_ATIVO`, `AGENDADOR_HORA` | Lembretes de recompra (padrão: 12h) |

Segredos ficam **só** no `.env`, que não vai para o git.

### WhatsApp em desenvolvimento

- Webhook: `POST /webhook/evolution`, com o token no cabeçalho `apikey`.
- Na Evolution: só o evento `MESSAGES_UPSERT`, "by events" e base64 desligados.
- O FastAPI roda no PC e fica exposto por um túnel (cloudflared). O endereço
  muda a cada reinício do túnel, e o webhook precisa ser atualizado.

## Testes

```bash
pytest -q
```

Não precisam do servidor, do WhatsApp nem da IA (usam banco em memória e fakes).
Hoje são 700 testes.

## Testes de carga

A pasta `teste/carga/` tem o script que simula vários tutores conversando ao mesmo
tempo (IA real, Evolution falsa, cópia do banco). Relatório completo, resultados e
backlog em `teste/carga/teste_de_estresse.md`.

```bash
python teste/carga/estresse.py --tutores 10 --dois-dias --sim-solto
```

Resumo (IA real, uma rodada de cada): 10, 20 e 25 tutores simultâneos fecharam
o agendamento sem perder mensagem; com 30 a fila de conexões do banco (15) estourou.
Teto de trabalho sugerido: cerca de 20 conversas ao mesmo tempo. Nenhum agendamento
duplicado em nenhuma rodada. O teste foi feito num PC; não vale automaticamente
para outro servidor (ex.: TV box).

## Estado do projeto

Etapas concluídas: base, agenda, painel, WhatsApp (webhook), IA com ferramentas,
loja e recompra, ajustes depois do teste no WhatsApp real.

## Estrutura

```
app/
  main.py            # cria o FastAPI, registra as rotas e serve o painel
  config.py          # configurações lidas do .env
  db.py              # conexão com o SQLite
  models.py          # tabelas (refletem o schema.sql)
  schemas.py         # entradas e saídas validadas (Pydantic)
  erros.py           # erros de negócio (ErroDeNegocio)
  erros_http.py      # tradução dos erros de negócio para HTTP
  relogio.py         # "agora" no fuso local (único relógio do sistema)
  cep.py             # consulta de CEP na BrasilAPI
  agendador.py       # APScheduler: lembretes de recompra
  init_db.py         # cria o banco a partir do schema.sql
  criar_admin.py     # cria o primeiro admin do painel
  servicos/          # REGRAS DE NEGÓCIO (agenda, pedidos, recompras...)
  rotas/             # endpoints do painel
  whatsapp/          # webhook, envio, conversa e lembretes
  ia/                # LLM, ferramentas e agente
static/              # painel (index.html e js/painel.js)
src/index.css        # tokens do Tailwind (@theme)
schema.sql           # fonte da verdade do banco
tests/               # testes (pytest)
teste/carga/         # teste de carga/estresse e relatório
```

Regra principal: a regra de negócio fica só em `servicos/`. O painel e a IA
chamam os mesmos serviços. A IA só conversa e escolhe ferramentas; quem
consulta, confere e grava é o código Python.
