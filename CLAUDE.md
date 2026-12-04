@AGENTS.md

# VetFlow: contexto para o Claude Code

## Quem sou eu
Tenho pouca experiência com Python. Explique em português simples e curto,
em 2 ou 3 linhas, o que cada arquivo novo faz. Trabalhe em etapas pequenas
e pare ao fim de cada uma para eu revisar.

## Projeto
Assistente de WhatsApp com IA para clínicas veterinárias e pet shops.
Projeto final do Senac, apresentação em 10/12/2026. Sem pagamento no bot,
custo próximo de zero. O schema.sql é a fonte da verdade do banco.

## Como rodar (Windows)
- .venv\Scripts\activate
- python -m uvicorn app.main:app --reload  (http://localhost:8000/docs)
- pytest -q  (não precisa do servidor)
- JWT_SEGREDO (32+ caracteres) e WEBHOOK_TOKEN (24+) ficam só no .env.
- O .venv foi recriado em 03/12/2026 neste PC (o antigo era de outro computador).
  Se quebrar: python -m venv .venv e .venv\Scripts\python -m pip install -r requirements.txt
- Túnel: cloudflared (instalado pelo winget) -> cloudflared tunnel --url http://localhost:8000
  e colar https://<endereço>/webhook/evolution na Evolution (o endereço muda a cada reinício).
- ferramentas.py e agente.py usam quebra de linha CRLF (conversa.py e os testes, LF):
  ao editar por script, preservar os bytes.

## Convenções
- "agora" é sempre parâmetro em servicos/ (nunca datetime.now()); as rotas
  usam app/relogio.agora_local().
- Erros de negócio herdam de ErroDeNegocio; a tradução para HTTP fica só em
  erros_http.py e no handler global do main.py.
- Entradas Pydantic com extra="forbid".
- Nunca imprimir nem logar telefone, nome, CPF, endereço ou corpo de mensagem.
- Não alterar schema.sql nem models sem me avisar. Não adicionar
  dependências sem me avisar.

## Como trabalhar comigo
- Depois de cada etapa: rode pytest -q e faça testes de mutação (quebrar o
  código de propósito, um por vez, e ver se algum teste falha), conferindo o
  sha256 do arquivo antes e depois. Mutação que sobrevive = falta teste.
- Se algo contradisser estas regras, avise antes de mudar.
- Se faltar informação, pergunte em vez de inventar.
- Não afirme detalhes da Evolution API (v2.3.7) sem eu conferir na
  documentação.

## Plano
1. Base do projeto ............................................ CONCLUÍDA
2. Serviço de agenda com testes ............................... CONCLUÍDA
3. Painel (rotas): login, clientes/endereços/pets, catálogo,
   expediente/bloqueios, agenda ............................... CONCLUÍDA
4. WhatsApp: 4A captura do payload real (removida depois);
   4B webhook em modo "eco" (payload.py, cliente_evolution.py,
   webhook.py, servicos/mensagens.py) ......................... CONCLUÍDA (192 testes)
5. IA com ferramentas (ia/llm.py, ia/ferramentas.py, ia/agente.py,
   whatsapp/conversa.py): cadastro LGPD, pets, horários, agendar,
   meus agendamentos, cancelar; validada no WhatsApp real ...... CONCLUÍDA (366 testes)
6. Loja e recompra (servicos/produtos, pedidos, recorrencias, relatorios;
   ia/ferramentas_loja.py; whatsapp/lembretes.py; app/agendador.py às 12h;
   rotas/loja.py) + painel em /painel (static/index.html, static/js/painel.js)
   ...................... CONCLUÍDA (538 testes; pedido com entrega e CEP
   validado no WhatsApp real em 15/11/2026)
7. Ajustes depois do teste no WhatsApp real (03/12/2026): retomada depois do
   pet, travas da LIÇÃO 4 (nome/porte/espécie/horário), data crua e nome no
   cadastro ............ CONCLUÍDA (700 testes). Validados no WhatsApp: retomada,
   espécie, horário e nome. Ainda NÃO validados lá: porte e data crua.
8. Painel novo visual + relatório de agendamentos (04/12/2026) ....
   CONCLUÍDA (714 testes): login, cabeçalho, hero, abas e todas as seções redesenhados
   (ver "Painel: visual e filtros").
9. Transbordo "Falar com um atendente" (04/12/2026) .......... CONCLUÍDA (754 testes).
   Ainda NÃO validado no WhatsApp real.

## Loja e recompra (como funciona)
- Pedido: baixa de estoque atômica (UPDATE ... WHERE estoque >= q) na mesma
  transação; cancelar devolve o estoque. Status: pendente -> confirmado ->
  separando -> pronto -> entregue (um passo por vez).
- Entrega usa o endereço PADRÃO do tutor; o bot cadastra endereço com
  confirmação. O endereço nunca vai para a IA (só "tem/não tem" e o bairro).
- Endereço por CEP: a IA pede CEP + número + complemento; app/cep.py consulta
  a BrasilAPI (CEP_API_URL) e o código completa rua/bairro/cidade. Se falhar
  (API fora, CEP não achado), a IA pede rua/bairro/cidade/UF SEM explicar o motivo.
- LIÇÃO 4: a IA inventa dados que o tutor não deu (bug real: número "123" com
  só o CEP; "Rua Augusta" do nada). O agente põe as mensagens do tutor em
  Contexto.textos_tutor e a ferramenta confere o número lá (tutor_escreveu);
  meu_endereco avisa que a IA não sabe a rua.
- Endereço salvo no meio de um pedido: o código chama a IA de novo com
  AVISO_RETOMAR e o resumo do pedido já vai junto com "Endereço salvo!".
- Produto pelo nome: aceita também "Nome (unidade)", como aparece na lista
  (bug real: "Tapete ... (30 un)" não era achado e o pedido entrou em loop).
  A trava aviso_para também barra "Posso prosseguir/seguir/continuar...?".
- Menu: resposta só com o número (ex.: "7") vira o pedido da opção (OPCOES_MENU).
- "Não" numa confirmação: nada grava e o bot pergunta o que corrigir
  (RESPOSTAS_NAO em whatsapp/conversa.py, uma frase por ação).
- Recompra: o agendador (12h, AGENDADOR_HORA) manda o lembrete das recorrências
  vencidas de quem aceita lembretes e já avança a próxima data; o pedido
  (origem 'recorrencia') só nasce com o "sim". Botões do painel: "Rodar
  recompras agora" e "Antecipar p/ hoje" (para a apresentação).
- "parar"/"voltar" (palavra sozinha) desligam/religam lembretes, pelo código.
- LIÇÃO 3: os resumos do sistema ("Responda somente...") ficam FORA do
  histórico enviado à IA (ela copiava o formato); depois de um texto barrado,
  a próxima chamada usa tool_choice "any" (obriga ferramenta).
- uvicorn com 1 worker (cada processo teria o seu agendador).
- Painel em MODO TESTE: Tailwind pelo navegador (@tailwindcss/browser 4.3.3 no
  <head>, com uma CÓPIA do @theme do src/index.css). DECIDIDO: manter assim
  enquanto ajustamos o visual; antes de hospedar, compilar uma vez com o CLI
  standalone (tailwindcss -i src/index.css -o static/css/painel.css --minify),
  trocar o <script>/<style> por <link href="css/painel.css"> e commitar o .css.
- Servidor de teste do painel: .claude/launch.json (porta 8001, agendador desligado).

## Painel: visual e filtros (04/12/2026)
- Mascote: static/img/gato/gato-<pose>.png (login, clinica, sistema, agendas, alertas, pet-shop,
  sucesso) e static/img/logo.jpg. vazioGato(pose, texto, dica) mostra o gato nos estados vazios.
- Login: gradiente na tela inteira + card branco sem borda. Hero com o gato "sistema" (some no celular).
- Cartões de números: 1 coluna no celular. Abas colam abaixo do cabeçalho ao rolar (54px / 70px).
- Clientes: LGPD é só um check ao lado do nome (hover mostra o aceite) + busca digitável.
- Pedidos: select de filtro (padrão "Em aberto"; todos os status). Produtos: filtro "estoque baixo".
- Recompras: busca por produto/tutor e filtro por data futura ("quais lembretes saem no dia X?"):
  GET /recorrencias/previsao?data= (servicos/recorrencias.lembretes_previstos).
- Relatório: chave Vendas | Agendamentos, atalhos de período (Hoje, 7 dias, Este mês, Mês passado).
  Agendamentos (só admin): GET /relatorios/agendamentos (inicio, fim, status, servico_id) em
  servicos/relatorios.py; gráficos por dia, status (rosca), serviços (top 6 + "Outros"), dia da
  semana e horário de pico; o laranja marca o maior valor.
- Cache: o script do index.html leva ?v=AAAAMMDD; ao mudar o painel.js, trocar o número.
- O banco local tem recompras SIMULADAS (para testar a previsão): se um servidor com agendador
  usar este banco, os lembretes saem de verdade. Pausar antes de usar em produção.

## IA (como funciona e lições aprendidas)
- LLM: Mistral pela API (formato OpenAI de chat), modelo mistral-small-latest.
  Trocar de provedor = LLM_URL e LLM_MODELO no .env (Ollama aceita o mesmo formato).
- Etapas da conversa em `conversas` (inicio, cadastro_nome, cadastro_confirmar_nome,
  cadastro_consentimento, livre, confirmar). Cadastro e confirmação são feitos pelo CÓDIGO, sem IA.
- Nome no cadastro (validar_nome / nome_suspeito em whatsapp/conversa.py): saudações
  ("Oi", "bom dia", "sim", "ok"... PALAVRAS_QUE_NAO_SAO_NOME) não viram nome; nome com 3+
  palavras ou com algo além de letras ("Pão de batata", "Maria da Silva", "Ana 123") pede
  "Posso te chamar de X? sim/não" antes do consentimento. Sem IA de propósito: o nome é
  digitado ANTES do consentimento LGPD e não deve sair para a API. DECIDIDO (03/12/2026):
  não usar IA para julgar nome.
- Ferramentas de ação (agendar, cancelar_agendamento, cadastrar_pet) NÃO gravam:
  devolvem a ação pendente + resumo MONTADO PELO CÓDIGO; só um "sim" grava.
  "Responda somente sim ou não": sim/não é reconhecido em Python.
- LIÇÃO 1: a IA fala por NOMES ("banho", "Thor") e data/hora, nunca por ids.
  Os resultados das ferramentas não ficam no histórico; um id "lembrado" é chute
  (bug real: pediu banho e agendou Vacinação). O código resolve nome -> id
  (servicos/nomes.py: nome igual > contido; ambíguo pergunta).
- LIÇÃO 2: a IA pode fingir uma ação ("Confirma?", "Cancelado!") sem chamar a
  ferramenta (bug real: disse "Cancelado!" sem cancelar). Trava em
  agente.aviso_para(): esse texto nunca chega ao tutor; a IA é avisada e tenta
  de novo; se insistir, o tutor recebe o menu.
- cliente_id vem do telefone; ferramentas usam extra="forbid" (LLM não manda ids).
- Para a IA vão só as últimas 10 mensagens (contando os resumos do sistema, que depois
  são descartados) e o primeiro nome; nunca o telefone.
- LIÇÃO 4 (a IA inventa o que o tutor não disse): travas no CÓDIGO em ia/ferramentas.py,
  todas conferindo Contexto.textos_tutor:
  - nome de pet que é só a espécie ("Cão", bug real) -> PALAVRAS_DE_ESPECIE; a IA pergunta o nome;
  - porte que o tutor não escreveu (bug real: "Jose" virou porte médio) -> descartado, fica
    "não informado" (PADROES_PORTE);
  - espécie cão/gato que o tutor não escreveu (bug real: "Pro Luiz" virou cão) -> a IA
    pergunta (PADROES_ESPECIE; "outro" não é conferido);
  - horário diferente do pedido (bug real: pediu 13h e a IA agendou 14:00 sem avisar) -> só
    compara a hora escrita COM MARCA (13h, 13hs, 15h45, 10:30) na ÚLTIMA mensagem
    (PADRAO_HORA_ESCRITA). "10", "a primeira", "duas da tarde" não são conferidos.
- Pet duplicado (bug real no teste de carga, 04/12/2026: o "Zeca" foi cadastrado 2 vezes e o bot
  não sabia qual usar): servicos/pets.criar_pet levanta PetJaCadastrado (409 no painel) se o tutor já
  tem pet ATIVO com o mesmo nome (sem diferenciar maiúsculas/acentos); a ferramenta cadastrar_pet
  recusa antes do resumo, com texto "já está na lista" (a trava aviso_para barra "cadastrado!").
- Data crua (bug real: "Hoje é 2026-12-03, quinta-feira"): o prompt proíbe e aviso_para
  barra AAAA-MM-DD (AVISO_DATA_CRUA); nesse caso a IA só reescreve, sem tool_choice "any".
  "Hoje é quinta" sem data crua depende só do prompt.
- Pet cadastrado no meio de um agendamento: depois do "sim" o código chama a IA de novo com
  AVISO_RETOMAR_PET e o resumo do agendamento vai junto ("Luiz cadastrado(a)!"), pela mesma
  _retomar_com_ia do endereço. Sem contexto (conversa longa, IA fora do ar) cai no texto de
  sempre: "... Quer agendar algum serviço?" (PERGUNTA_APOS_PET).
- Informações da clínica (endereço, horário, contato, emergência, pagamento, entrega,
  FAQ) ficam em app/dados/clinica.md; a ferramenta informacoes_clinica só lê
  (servicos/clinica.py). Equipe fica FORA de propósito. O horário escrito lá tem
  que bater com o expediente do painel (mudou um, muda o outro). Opção 10 do menu.

## Transbordo para atendente (04/12/2026)
- "atendente"/"humano"/"humana" em mensagem curta (até 6 palavras) ou "11" LOGO depois do menu ->
  RESPOSTA_ATENDENTE e etapa "humano" (pediu_atendente em whatsapp/conversa.py, sem IA; descarta
  confirmação pendente). Só para quem tem cadastro; "parar"/"voltar" continuam valendo.
- Em "humano" o bot não responde (responder_mensagem devolve None; o webhook não envia nem grava saída).
  O atendente responde pelo WhatsApp da clínica (fromMe já é ignorado).
- Painel: aba Atendimento (GET /atendimentos, POST /atendimentos/{conversa_id}/devolver, só admin;
  servicos/conversas.py) e contador em ResumoPainel.atendimentos_aguardando. Devolver não manda
  mensagem ao tutor.
- Rede de segurança: depois de HORAS_ATENDIMENTO_HUMANO (24 h) o bot volta sozinho; o lembrete de
  recompra trata "humano" vencido como conversa livre (senão pararia para sempre).
- O artigo (seção 4.6) descreve exatamente isso.

## WhatsApp (o que já sabemos)
- Webhook: POST /webhook/evolution, token no cabeçalho "apikey" (ou ?token=).
- Só MESSAGES_UPSERT, "by events" e base64 desligados.
- Envio: POST {EVOLUTION_API_URL}/message/sendText/{instância}, corpo
  {"number", "text"} (conferido no código-fonte da Evolution v2).
- Ignorados: fromMe, grupos (@g.us), status (@broadcast), só @lid sem número.
- Telefone do JID: só 55 + 12/13 dígitos (não usar normalizar_telefone).
- Servidor (TV box): túnel FIXO configurado em 04/12/2026 (o endereço não muda mais; ele fica só na
  Evolution e no servidor, não escrever aqui nem no repositório público).
- Dev: FastAPI no PC + cloudflared quick tunnel; o endereço muda a cada
  reinício e o webhook precisa ser atualizado.

## Pendências (deixar para o fim)
- Compilar o CSS do painel com o CLI do Tailwind (ver "Loja e recompra").
- Painel, antes de hospedar: apagar ilustracaoCao (sem uso) e a referência a botao-rodar-hero em
  painel.js; trocar a senha de teste do admin local por uma forte; pausar as recompras simuladas.
- Se começarem a chegar mensagens só com @lid, achar outra forma de obter o telefone.
- Testar ao vivo no WhatsApp: "parar"/"voltar" e o lembrete de recompra pelo agendador.
- Histórico da IA: a retomada (pet/endereço) e o "Sim" solto perdem o contexto em conversa
  longa (muitos "não" seguidos), porque LIMITE_HISTORICO=10 conta os resumos do sistema antes
  de descartá-los. Ideia: descartar esses resumos ANTES de cortar e subir o limite para uns 16
  (agente.responder). O "Sim" solto às vezes vira menu (a IA não sabe o que ele confirma).
- Teste de carga/estresse: teste/carga/estresse.py (10 tutores simultâneos, IA real, Evolution falsa,
  cópia do banco). Relatório e backlog em teste/carga/teste_de_estresse.md. BACKLOG: erro HTTP 400 da
  Mistral (~4-6% das mensagens no teste; histórico terminando em mensagem do bot porque o webhook envia
  a resposta antes de gravá-la; corrigir em agente.montar_mensagens ou gravar a saída antes de enviar).
- Muitos clientes ao mesmo tempo (teste/carga/teste_de_estresse.md, rodadas 6 e 7, IA real): 10 tutores
  simultâneos = 10 de 10 ok. 30 simultâneos = 29 de 30, mas a FILA DE CONEXÕES DO BANCO estourou
  (pool de 15 em db.py; cada mensagem segura a conexão enquanto a IA pensa): 2 mensagens perdidas
  (registrar_entrada) e 1 resposta enviada sem gravar (registrar_saida); resposta mediana 8,6 s, máx 44 s.
  Sem 429 da Mistral (custo no mês: US$ 0,24 de 15 depois de todas as rodadas; ~US$ 0,00016 por mensagem). Rodadas de 20 e 25 passaram sem estouro (uma rodada de cada, sem folga em 25); teto de trabalho sugerido ~20. Limite do pool: ~15
  conversas ao mesmo tempo. Correção sugerida: soltar a conexão (commit/rollback) antes de chamar a IA.
  Duas mensagens do mesmo telefone em milissegundos rodam em paralelo.
- Modelo: mantido mistral-small-latest. DECIDIDO (03/12/2026) não trocar para o medium agora
  (não resolve o histórico e as travas foram afinadas com o small).
- Relatório de agendamentos: FEITO (04/12/2026), só admin. GET /relatorios/agendamentos
  (inicio, fim, status, servico_id); a conta fica em servicos/relatorios.py. No painel é a
  chave "Agendamentos" dentro da aba Relatório (período, status e serviço).