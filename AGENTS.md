# VetFlow: regras do projeto

Assistente de WhatsApp com IA para clínicas veterinárias e pet shops:
agendamento de serviços, recompra recorrente de produtos e painel administrativo.
Projeto acadêmico (Senac), prazo final 10/12/2026. Prioridade: simples, correto e fácil de entender.

## STACK (não trocar sem pedir)
- Python 3.12, FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.0 + SQLite (modo WAL, foreign keys ligadas)
- APScheduler para tarefas agendadas (lembretes de recompra)
- Evolution API v2 (Docker) como gateway do WhatsApp, via webhook
- LLM atrás de uma interface única (provedor configurável por .env: API ou Ollama local)
- pytest para testes
- Painel: HTML + JavaScript puro + Tailwind CSS v4 (servido pelo próprio FastAPI em /static)
- Idioma: nomes de tabelas, mensagens ao usuário e comentários em português (pt-BR).
  Nomes de variáveis e funções em português sem acento (ex.: criar_agendamento).

## ARQUITETURA EM CAMADAS
```
Painel (HTML/JS) ──▶ rotas/ ──┐
                              ├──▶ servicos/ ──▶ banco (SQLite)
WhatsApp ──▶ whatsapp/webhook ──▶ ia/ ──┘
```
Estrutura de pastas:
```
app/
  main.py          # cria o FastAPI e registra rotas
  config.py        # settings lidos do .env
  db.py            # engine, sessão, get_db
  models.py        # tabelas (SQLAlchemy)
  schemas.py       # entradas/saídas (Pydantic)
  erros.py         # exceções de negócio
  servicos/        # REGRAS DE NEGÓCIO (agenda, pedidos, clientes)
  rotas/           # endpoints HTTP do painel
  whatsapp/        # webhook, cliente_evolution, conversa
  ia/              # ferramentas (tools) e agente
static/            # painel
tests/
```

## REGRAS DE OURO
1. **Regra de negócio só em `servicos/`.** Rotas, webhook e IA apenas recebem dados, chamam um serviço e devolvem o resultado. Nenhuma conta de horário, estoque ou preço fora de `servicos/`.
2. **`servicos/` não conhece HTTP, WhatsApp nem IA.** Recebe dados simples, devolve dados ou levanta uma exceção de `erros.py`.
3. **Painel e IA chamam o MESMO serviço.** Nunca duplicar lógica. Cada entrada traduz o resultado à sua maneira
   (rota: código HTTP; IA: dicionário `{"ok": bool, "mensagem": str}`).
4. **Erros de negócio são exceções com nome** (ex.: `HorarioIndisponivel`, `ClienteNaoEncontrado`). Nunca engolir exceção com `except: pass`.
5. **Toda entrada é validada com Pydantic**, inclusive o que vem do LLM.
6. **Segredos e URLs só no `.env`**, lidos por `config.py`. Nunca no código nem em commit. Manter `.env.example` atualizado.
7. **Funções pequenas, com type hints e docstring curta.** Preferir código simples e legível a soluções "espertas".

## BANCO DE DADOS
- O schema oficial está em `schema.sql`. Os `models.py` devem refletir exatamente esse arquivo. Se algo faltar, perguntar antes de inventar coluna ou tabela.
- Ao conectar: `PRAGMA foreign_keys=ON` e `PRAGMA journal_mode=WAL`.
- **Zero duplo agendamento:** a garantia final é a restrição `UNIQUE` do banco, dentro de uma transação. O código captura `IntegrityError`, faz `rollback` e levanta `HorarioIndisponivel`. Nunca confiar só em "consultar e depois gravar".
- Horários livres **não são gravados**: são calculados por uma única função em `servicos/agenda.py`
  (expediente - bloqueios - agendamentos já feitos, dividido pela duração do serviço, respeitando capacidade, antecedência mínima e janela máxima de `configuracoes`).
- Senhas de usuários do painel: sempre hash (bcrypt ou argon2), nunca texto puro.
- Clientes (tutores) não têm senha: são identificados pelo telefone do WhatsApp.

## WHATSAPP (Evolution API)
- Webhook: validar o token/apikey, **responder 200 imediatamente** e processar em segundo plano (`BackgroundTasks`).
- Ignorar mensagens enviadas pelo próprio bot (`fromMe`), mensagens de grupo e eventos que não sejam de mensagem.
- Guardar o ID de cada mensagem e **descartar duplicadas** (webhooks podem ser reenviados).
- Identificar o cliente **pelo telefone do webhook**, nunca por dado informado pelo LLM.
- Manter o estado da conversa na tabela `conversas` (telefone, etapa, dados parciais) para o bot não perder o contexto.
- O envio de mensagens fica isolado em `whatsapp/cliente_evolution.py`, com timeout e retentativa limitada.
- Conferir a documentação da versão usada da Evolution API antes de assumir formato de payload ou rota.

## IA (LLM)
- A IA **só interpreta e conversa**. Quem consulta, bloqueia horário e grava é o código Python.
- Usar tool calling com as ferramentas de `ia/ferramentas.py`
  (ex.: `ver_horarios_livres`, `agendar`, `criar_recompra`, `cancelar_agendamento`).
  Se o modelo não suportar tool calling com confiança, pedir JSON `{intencao, dados}` e validar com Pydantic.
- Toda ação que grava (agendar, pedir, cancelar) exige **confirmação explícita do tutor** antes de executar.
- `cliente_id` é injetado pelo código, nunca vem dos argumentos do LLM.
- Se o LLM devolver formato inválido ou a intenção for incerta: pedir esclarecimento ou oferecer um menu numerado. Nunca adivinhar.
- Limitar o histórico enviado ao LLM (últimas N mensagens) e nunca enviar dados pessoais desnecessários.
- O bot não processa pagamentos.

## RECOMPRA RECORRENTE
- Tabela `recorrencias` (cliente, produto, intervalo, próxima data, endereço ou "retirada").
- O APScheduler roda dentro do app, busca recorrências vencidas e envia o lembrete pedindo confirmação.
- Respeitar opt-out: se o tutor disser "parar", marcar `aceita_lembretes = 0` e nunca mais enviar mensagem automática.

## SEGURANÇA E LGPD
- Painel exige login e papéis (`admin`, `atendente`, `veterinario`); relatório de vendas só para `admin`.
- Coletar só o necessário; registrar consentimento no cadastro do cliente.
- Nunca registrar dados sensíveis (CPF, endereço completo) em logs.
- Prevenir SQL injection usando sempre o ORM ou parâmetros, nunca concatenar SQL.

## TESTES
- Obrigatório testar `servicos/agenda.py`: cálculo de horários livres, bloqueios, conflito de horário, capacidade.
- Banco de teste em memória. Testes não podem chamar WhatsApp nem LLM reais (usar fakes).
- Rodar `pytest` antes de dizer que uma etapa está concluída.

## FRONT-END (painel)
- Seguir o guia de estilo visual do projeto (seção "ESTILO VISUAL" abaixo ou arquivo `ESTILO.md`).
- Tailwind com tokens definidos em `src/index.css` (`@theme`); sem cor hex solta nos componentes.
- O painel consome a API do FastAPI via `fetch`; sem frameworks pesados.

## ESTILO VISUAL
Antes de criar ou alterar qualquer tela, componente ou CSS do painel,
leia o arquivo ESTILO.md na raiz do projeto e siga-o à risca
(paleta, tipografia, componentes e tokens do Tailwind).
Não use cores, fontes ou sombras que não estejam definidas lá.

## COMO TRABALHAR
- Trabalhar em **etapas pequenas** e parar ao fim de cada uma para eu revisar.
- Antes de criar ou alterar arquivos, listar rapidamente o que vai fazer.
- Não adicionar dependências sem justificar e sem atualizar `requirements.txt`.
- Explicar em 2 ou 3 linhas, em português simples, o que cada arquivo novo faz (o autor está aprendendo Python).
- Em caso de dúvida sobre regra de negócio, **perguntar** em vez de supor.

## EVITAR
- Lógica de negócio dentro de rotas, webhook ou prompts.
- Variáveis globais mutáveis e estado em memória que se perca ao reiniciar.
- Código duplicado entre painel e IA.
- Reescrever arquivos inteiros quando uma pequena alteração resolve.
- Colocar chaves, tokens ou senhas no código.