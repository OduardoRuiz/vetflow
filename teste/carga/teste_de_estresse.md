# Teste de estresse do VetFlow (04/12/2026)

Objetivo: saber se o bot aguenta vários tutores ao mesmo tempo antes de mostrar o QR code na
apresentação (10/12/2026).

## Como o teste foi feito

- 10 tutores falando ao mesmo tempo, cada um com a jornada completa: "Oi" → nome → "sim"
  (consentimento) → pedir banho → cadastrar o pet → "sim" → confirmar o agendamento.
- Servidor do app numa **cópia** do banco (porta 8002, sem os clientes reais). O `vetflow.db`
  real não foi tocado. Cópia e logs foram apagados no fim.
- **Evolution falsa** na porta 8003: recebe o `sendText` no lugar da Evolution real (nada foi enviado).
- Webhook real (`POST /webhook/evolution`) com payload `messages.upsert`, token no cabeçalho `apikey`.
- **IA real** (Mistral, `mistral-small-latest`). Telefones falsos (`5511988000000` a `...009`).
- Todos pediram **segunda-feira, 07/12**, em horários repetidos de propósito para forçar conflito.
- Rodei catorze vezes (nove no PC e cinco na TV Box): a 1ª para medir, a 2ª com diagnóstico do erro HTTP 400 da Mistral e a 3ª
  guardando as conversas completas (seção "Logs das conversas") e a 4ª testando o "sim" solto depois
  do cadastro do pet (seção "4ª rodada"); a 5ª conferiu o script salvo e achou o pet duplicado; a 6ª (10 tutores) e a 7ª (30 tutores, semana seguinte) vieram depois da correção do pet; a 8ª (20) e a 9ª (25) buscaram o meio-termo seguro.
- Scripts guardados nesta pasta (`teste/carga/`): `estresse.py` (o teste) e `diag_servidor.py` (diagnóstico do 400).
  As rodadas 1 a 4 usaram versões anteriores desses scripts; a versão salva é a consolidada (ver "Como repetir o teste").

## Resumo comparativo: 10, 20, 25 e 30 tutores ao mesmo tempo

Todas as rodadas com IA real (Mistral), depois da correção do pet duplicado, com o "sim" solto depois do pet
(`--sim-solto`). 10 tutores em 2 dias (`--dois-dias`); 20, 25 e 30 espalhados de segunda a sexta (`--semana`).
Uma rodada de cada. Dados tirados dos arquivos em `teste/carga/resultados/`.

| Item | 10 tutores | 20 tutores | 25 tutores | 30 tutores |
|---|---|---|---|---|
| Tutores ao mesmo tempo | 10 | 20 | 25 | 30 |
| Dias da agenda usados | 2 | 5 | 5 | 5 |
| Tutores que fecharam o agendamento | 10/10 ✅ | 20/20 ✅ | 25/25 ✅ | 29/30 |
| Agendamentos gravados no banco | 10 | 20 | 25 | 29 |
| Pets cadastrados | 10 | 20 | 25 | 29 |
| **Mensagens enviadas pelos tutores** | 82 | 170 | 203 | 246 |
| Mensagens por tutor (média) | 8,2 | 8,5 | 8,1 | 8,2 |
| Mensagens gravadas (entrada / saída) | 82 / 82 | 170 / 170 | 203 / 203 | 244 / 243 |
| Respostas que chegaram ao tutor | 82 | 170 | 203 | 244 |
| Mensagens sem resposta | 0 | 0 | 0 | 2 |
| Duração total | 64,2 s | 86,7 s | 90,3 s | 152,6 s |
| Vazão (mensagens por minuto) | 76,6 | 117,6 | 134,9 | 96,7 |
| Webhook HTTP: respostas diferentes de 200 | 0 | 0 | 0 | 0 |
| Webhook HTTP: mediana | 1.0 ms | 3.5 ms | 1 ms | 5.0 ms |
| Webhook HTTP: p95 | 225 ms | 171 ms | 519 ms | 2302 ms |
| Webhook HTTP: máximo | 897 ms | 1520 ms | 3448 ms | 4252 ms |
| Resposta ao tutor: mediana | 3,3 s | 5,0 s | 7,2 s | 8,6 s |
| Resposta ao tutor: p90 | 8,3 s | 13,4 s | 18,5 s | 19,8 s |
| Resposta ao tutor: máximo | 33,6 s | 27,1 s | 29,7 s | 44,0 s |
| Respostas acima de 10 s | 2 (2%) | 44 (26%) | 81 (40%) | 106 (43%) |
| Respostas acima de 20 s | 1 (1%) | 7 (4%) | 15 (7%) | 24 (10%) |
| Respostas acima de 30 s | 1 | 0 | 0 | 6 |
| **Fila de conexões do banco estourou** | 0 | 0 | 0 | 3 |
| Mensagens perdidas (entrada não gravada) | 0 | 0 | 0 | 2 |
| Tracebacks no servidor | 0 | 0 | 0 | 3 |
| Erro 400 da Mistral (bug do histórico) | 0 | 2 | 0 | 0 |
| Erro 429 da Mistral (limite de uso) | 0 | 0 | 0 | 0 |
| "Instabilidade" vista pelos tutores | 0 | 3 | 0 | 0 |
| "database is locked" | 0 | 0 | 0 | 0 |
| Respostas barradas pela trava da IA | 0 | 5 | 4 | 2 |
| Mensagens repetidas descartadas | 0 | 0 | 0 | 0 |
| "Sim" solto depois do pet (levou ao resumo) | 10 | 19 | 25 | 28 |
| Sobreposição de agendamentos | 0 | 0 | 0 | 0 |
| Mesmo profissional e horário repetidos | 0 | 0 | 0 | 0 |
| Tutor com mais de um agendamento | 0 | 0 | 0 | 0 |
| Banco: integridade | ok | ok | ok | ok |
| Banco: violações de chave estrangeira | 0 | 0 | 0 | 0 |
| Conversas paradas fora da etapa "livre" | 0 | 0 | 0 | 0 |

Como ler: a linha "Fila de conexões do banco estourou" conta eventos (cada um aparece 3 vezes no log). "Mensagens
perdidas" é o que o tutor enviou menos o que chegou a ser gravado. Todas as rodadas usam o mesmo cenário (agendar banho,
cadastrando o pet no meio), então o número de mensagens por tutor é parecido (8 a 10).

**Em uma frase:** até 25 tutores simultâneos não perdeu nenhuma mensagem nem estourou a fila de conexões; com 30 estourou.
O tempo de resposta cresce de forma contínua com a carga. **Decisão de 04/12/2026: a correção da fila de conexões fica no
backlog por enquanto.**

**Sinal de saturação:** a vazão (mensagens atendidas por minuto) sobe de 77 (10 tutores) para 118 (20) e 135 (25), e **cai para
97 com 30**. Passou do ponto em que mais conversas simultâneas significam mais trabalho feito: a partir daí o sistema só enfileira
(e, com 30, perde mensagens). A fatia de respostas acima de 10 s também mostra isso: 2% (10), 26% (20), 40% (25) e 43% (30).

## Resultado: o que funcionou

| Item | 1ª rodada | 2ª rodada |
|---|---|---|
| Mensagens dos tutores / respostas do bot | 122 / 122 | 112 / 112 |
| Webhook devolveu 200 | todas | todas |
| Tempo do webhook | mediana 2 ms, máx 150 ms | (igual) |
| Tempo da resposta ao tutor | mediana 3,3 s, p90 7,5 s, máx 10,7 s | parecido |
| Agendamentos criados | 7 | 8 |
| Sobreposição / duplo agendamento | 0 | 0 |
| Integridade do banco / chaves estrangeiras | ok / 0 violações | ok / 0 violações |
| "database is locked", Traceback, fila de conexões estourada | 0 | 0 |
| Erro 429 (limite da Mistral) | 0 | 0 |
| Mensagem repetida ou sem resposta | 0 | 0 |

Conclusão: o servidor, o banco e a agenda aguentaram 10 tutores simultâneos. A trava do banco
(UNIQUE) funcionou: tutores que queriam o mesmo horário foram redirecionados para outro.

## Problema 1: sobrou gente sem horário (NÃO é bug)

Na 1ª rodada 3 tutores não fecharam; na 2ª, 2. Causa: **faltou vaga**.

- Banho só é feito por **um** profissional (Carlos Lima, esteticista). O Banho dura 60 min.
- Na segunda ele atende 08–12 e 14–18, ou seja, **8 vagas** (8h, 9h, 10h, 11h, 14h, 15h, 16h, 17h).
- Eram 10 tutores para 8 vagas. Na 2ª rodada as 8 vagas foram ocupadas, uma por tutor.
- O bot respondeu certo: "esse horário não está livre, os livres são...".
- Na 1ª rodada o meu script também não entendeu respostas como "16h, 16h30 ou 17h" (limite do script,
  corrigido na 2ª rodada).
- Erro meu no desenho: supus 2 profissionais para banho. A Dra. Ana só atende consulta e vacina.

## Problema 2: HTTP 400 da Mistral (BUG REAL, pequeno)

- Frequência: 4 vezes em 122 mensagens (1ª rodada) e 5 em 112 (2ª), cerca de 4%.
- O que o tutor vê: "instabilidade". Se ele repetir a mensagem, funciona.
- Resposta da Mistral nas 5 ocorrências (idêntica):
  `Expected last role User or Tool (or Assistant with prefix True) for serving but got assistant`
  (código 3230, `invalid_request_message_order`).
- Ou seja: o app mandou à IA um histórico que **termina com uma mensagem do bot**. A Mistral exige
  que termine com uma mensagem do tutor (ou de ferramenta).
- Papéis enviados nas falhas: `system, user, assistant, user, assistant` (e variações). Em todas, a
  mensagem do tutor foi gravada ANTES da resposta anterior do bot.

### Causa (confirmada no código)

Em `app/whatsapp/webhook.py` a ordem é: `registrar_entrada` (linha 53) → responder → **enviar** a
resposta (linha 58) → `registrar_saida` (linha 63). A resposta chega ao tutor **antes** de ser gravada.
Se a próxima mensagem do tutor chegar e for gravada nesse intervalo, a ordem no `mensagens_log`
(por `id`) fica: tutor, bot-anterior-ainda-não-gravado, e o histórico termina em "assistant".

No teste isso acontece o tempo todo porque o tutor simulado responde em milissegundos. **No uso real
é raro** (uma pessoa leva segundos para digitar), **mas existe um caso real**: o tutor mandar
**duas mensagens seguidas** ("oi" e "quero agendar") enquanto a IA ainda processa a primeira. A
resposta da 1ª é gravada depois da 2ª, e a IA da 2ª pode ver o histórico terminando no bot.

### Correções possíveis (nenhuma aplicada; aguardando decisão)

1. **Simples e segura (recomendada):** em `agente.responder`/`montar_mensagens`, se o histórico terminar
   com "assistant", descartar essas mensagens finais (ou mover a última do tutor para o fim). Pequena,
   fica toda no agente, e testável com fakes.
2. Gravar a saída (`registrar_saida`) antes de enviar. Reduz a janela, mas se o envio falhar fica
   registrada uma resposta que o tutor não recebeu.
3. Tratar o 400 como "tentar de novo sem o último assistant". Remendo; a 1 resolve melhor.

## Riscos que continuam abertos

- **Mensagens do mesmo telefone em paralelo** rodam ao mesmo tempo (duas threads). A correção 1 acima
  cobre o 400, mas as duas ainda podem responder em duplicidade. Não vimos dano no banco.
- **Limite de uso da Mistral:** a 429 não apareceu com 10 simultâneos (até 4 chamadas por mensagem).
  Com muitos mais, o app mostra "instabilidade" (e repete a chamada 1 vez, 2 s depois).
- **Não testado:** Evolution/WhatsApp de verdade, áudio e imagem, mensagens só com `@lid`,
  "parar"/"voltar", lembrete de recompra no agendador.
- **Túnel do cloudflared** continua expondo `/docs` e o login do painel: parar depois dos testes
  (`Stop-Process -Name cloudflared`).
- Histórico da IA: `LIMITE_HISTORICO=10` conta os resumos do sistema antes de descartá-los; "Sim"
  solto às vezes vira menu (pendência antiga do CLAUDE.md).

## Veredito para a apresentação

O lado do VetFlow está seguro com 10 tutores simultâneos: sem erro de banco, sem duplo agendamento,
webhook sempre rápido. Dá para mostrar o QR code. Para a plateia mandando mensagem ao mesmo tempo, vale
corrigir antes o erro 400 (correção 1), que é pequeno, e combinar que as pessoas mandem uma mensagem
por vez no começo. Lembre que o Banho tem só 8 vagas por dia: na demo, use vários dias ou serviços.

## Como repetir o teste

Pré-requisitos: venv criado, `vetflow.db` na raiz do projeto e a chave da Mistral no `.env`.
O servidor real (porta 8000) pode ficar ligado; o teste usa as portas 8002 e 8003.

```powershell
.venv\Scripts\python.exe teste\carga\estresse.py                           # 10 tutores, todos na próxima segunda
.venv\Scripts\python.exe teste\carga\estresse.py --dois-dias               # metade segunda, metade terça (menos falta de vaga)
.venv\Scripts\python.exe teste\carga\estresse.py --sim-solto               # depois do pet, o tutor responde só "sim" (4ª rodada)
.venv\Scripts\python.exe teste\carga\estresse.py --tutores 30 --dois-dias  # teste de capacidade (gasta mais uso da Mistral)
```

O que o script faz: copia o `vetflow.db` para a pasta temporária do Windows (`%TEMP%\vetflow_carga`),
apaga da **cópia** os clientes e agendamentos, sobe a Evolution falsa (8003) e o app (8002), dispara os
tutores ao mesmo tempo, imprime as métricas e apaga a cópia. O banco real não é tocado.

Arquivos que ficam em `%TEMP%\vetflow_carga`: `estresse_resultado.json` (métricas), `estresse_conversas.json`
(conversas completas), `estresse_servidor.log` e, se houve erro 400, `diag_400.jsonl` (motivo e sequência de papéis).

Cuidados:
- Cada mensagem pode fazer até 4 chamadas à Mistral: com 30+ tutores, vigie erro 429 (limite de uso).
- Com 1 dia só, o Banho tem 8 vagas (um profissional): mais de 8 tutores = alguns ficam sem vaga, e isso não é bug.
- As datas pedidas são calculadas a partir de hoje (próxima segunda e terça, com 3 dias de folga).
- Os resultados deste arquivo vieram de versões anteriores do script (datas fixas em 07/12 e 08/12).

## Informações úteis que complementam o teste

**Vagas por dia (lidas do banco, dá para planejar a demo):**

| Serviço | Quem atende | Duração | Vagas em dia útil | Sábado |
|---|---|---|---|---|
| Consulta veterinária / Vacinação | Dra. Ana Souza | 30 min | 16 | 8 |
| Banho | Carlos Lima | 60 min | 8 | 4 |
| Banho e tosa | Carlos Lima | 120 min | 4 | 2 |

Banho e Banho e tosa dividem o mesmo profissional: um tira vaga do outro. Expediente de ambos:
seg a sex 08–12 e 14–18, sábado 08–12 (domingo fechado). Configuração: horários de 30 em 30 min,
antecedência mínima de 2 h, janela máxima de 30 dias.

**Mais achados da 3ª rodada:**

- **O 400 aumenta quando o bot responde rápido.** 7 de 113 mensagens (6%), contra 4 de 122 e 5 de 112 nas
  rodadas anteriores. Em todas, a mesma mensagem de erro e a mesma causa (histórico terminando em "assistant").
- **O 400 pode virar cascata.** Em uma ocorrência o último item do histórico era a própria mensagem
  "Estou com uma instabilidade agora": o tutor repetiu a mensagem, a resposta de erro foi gravada fora de
  ordem e o histórico quebrou de novo. Um 400 pode, portanto, gerar outro 400 em seguida.
- **A trava da IA funcionou:** 1 resposta barrada ("ação sem ferramenta") e a IA tentou de novo sem o tutor ver.
- **Quando o dia lota, o bot repete a mesma frase** ("não tem horário livre... posso verificar outro dia?").
  Está correto e educado, mas nos logs de Diego e Fabio ele não oferece outro dia sozinho; só pergunta.
  Para a demo vale o tutor pedir outro dia (ex.: terça) quando ouvir isso.
- **Porte "não informado" é salvo** quando o tutor só diz "Toby, cachorro". É a trava da LIÇÃO 4 funcionando
  (não inventa porte), mas o cadastro fica incompleto. Decisão de produto: perguntar o porte ou deixar assim.
- **Tempo por mensagem:** de 1,9 s (só o código, sem IA) até ~9 s (a IA chama ferramenta e depois responde:
  até 4 chamadas à Mistral). Com a plateia, avise que a resposta pode levar alguns segundos.
- **O teste não cobre:** Evolution/WhatsApp reais (quedas, reenvio de webhook, atraso do celular), áudio,
  imagem, figurinha, mensagens de grupo e lembrete automático de recompra.
- **Como interpretar "instabilidade" na demo:** se aparecer, é este bug de ordem do histórico ou o limite
  da Mistral. Peça ao tutor para repetir a mensagem; na maioria das vezes passa.

## Logs das conversas (3ª rodada, 04/12/2026 00:33)

**Importante:** guardo aqui só a 3ª rodada. Nas duas primeiras eu não tinha salvado as conversas e apaguei
o banco de teste na limpeza; dessas ficaram só os números acima e os 5 trechos de erro 400 da seção
"Problema 2". A 3ª rodada usa o mesmo script e o mesmo cenário. Todos os nomes, pets e telefones são falsos.

Resumo da 3ª rodada: 113 mensagens, 8 agendamentos (as 8 vagas do banho), 7 erros HTTP 400 (6%),
1 resposta barrada pela trava da IA, 0 erro 429, 0 Traceback, 0 "database is locked", banco íntegro,
sem sobreposição. Webhook: mediana 4 ms, máx 146 ms. Resposta ao tutor: mediana 3,8 s, p90 7,9 s, máx 9,3 s.
Os 2 tutores sem agendamento (Diego e Fabio) ficaram assim por falta de vaga.

| Tutor | Pediu | Fechou | Mensagens | Agendado | "Instabilidade" |
|---|---|---|---|---|---|
| Ana (Rex) | 8h | sim | 14 | segunda, 07/12 às 17:00 | 2 |
| Bruno (Thor) | 8h | sim | 12 | segunda, 07/12 às 16:00 | 1 |
| Carla (Mel) | 9h | sim | 9 | segunda, 07/12 às 08:00 | 0 |
| Diego (Bidu) | 9h | não (sem vaga) | 18 | — | 2 |
| Elisa (Luna) | 9h | sim | 8 | segunda, 07/12 às 09:00 | 0 |
| Fabio (Nina) | 10h | não (sem vaga) | 18 | — | 2 |
| Gabriela (Zeca) | 10h | sim | 8 | segunda, 07/12 às 10:00 | 0 |
| Hugo (Fred) | 14h | sim | 10 | segunda, 07/12 às 11:00 | 0 |
| Iris (Lola) | 14h | sim | 8 | segunda, 07/12 às 14:00 | 0 |
| Joel (Toby) | 15h | sim | 8 | segunda, 07/12 às 15:00 | 0 |

Legenda: **Tutor** = mensagem enviada ao webhook; **Bot (Ns)** = resposta recebida na Evolution falsa, com o tempo desde o envio.

<details>
<summary>Ana (Rex), pediu 8h, 14 trocas</summary>

**Tutor:** Oi

**Bot (2.3s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Ana

**Bot (2.0s):**
> Prazer, Ana! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.2s):**
> Prontinho, Ana! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Rex na segunda-feira (dia 7) às 8h

**Bot (7.2s):**
> Ana, antes de agendar o banho do Rex, preciso cadastrar ele como pet. Posso fazer isso agora? 🐶

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (5.5s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (5.3s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (8.2s):**
> Ana, o horário das *8h* na segunda-feira (07/12) está livre para banho! 🐾
> 
> Mas antes, preciso cadastrar o *Rex* como seu pet. Posso fazer isso agora? É só me dizer a espécie (cachorro, gato ou outro) e o porte dele (pequeno, médio ou grande).

**Tutor:** Rex, cachorro

**Bot (2.7s):**
> Confirma o cadastro do pet?
> • Nome: Rex
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (4.7s):**
> Rex cadastrado(a)! 🐾
> 
> Perfeito! O horário das *8h* na segunda-feira (07/12) está livre para o banho do *Rex*. 🐾
> 
> Posso agendar para você?

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (4.2s):**
> Ana, esse horário não está mais livre para banho do *Rex* 😕
> 
> Posso verificar outros horários livres para você? É só me dizer outra data ou horário que prefira! 🐾

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (4.2s):**
> Ana, os horários livres para *banho* do *Rex* na segunda-feira (07/12) são:
> *16h*, *16h30* ou *17h* 🐾
> 
> Qual você prefere?

**Tutor:** 16h

**Bot (3.7s):**
> Poxa, *16h* não está mais livre para o banho do *Rex* 😕
> 
> Os horários livres para segunda (07/12) são:
> *16h30* ou *17h* 🐾
> 
> Qual você prefere?

**Tutor:** 17h

**Bot (2.3s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Rex
> • Quando: segunda, 07/12 às 17:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.9s):**
> Agendado! ✅ segunda, 07/12 às 17:00. Até lá! 🐾

</details>

<details>
<summary>Bruno (Thor), pediu 8h, 12 trocas</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Bruno

**Bot (1.8s):**
> Prazer, Bruno! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.8s):**
> Prontinho, Bruno! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Thor na segunda-feira (dia 7) às 8h

**Bot (7.4s):**
> Ah, Bruno! O Thor não está cadastrado aqui. Posso cadastrar ele rapidinho para você? 🐶
> 
> Basta me dizer:
> - Espécie (cachorro/gato/outro)
> - Porte (pequeno/médio/grande)
> 
> Assim a gente agiliza o agendamento! 😊

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Thor

**Bot (8.5s):**
> Bruno, o horário das *8h* está livre para *banho* no dia *07/12*! 🐕
> 
> Mas antes, preciso cadastrar o *Thor* para agendar. Pode me dizer:
> - Espécie (*cachorro*, *gato* ou *outro*)
> - Porte (*pequeno*, *médio* ou *grande*)?
> 
> Assim a gente faz tudo rapidinho! 😊

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Thor

**Bot (5.4s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Thor

**Bot (3.9s):**
> Confirma o cadastro do pet?
> • Nome: Thor
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (4.7s):**
> Thor cadastrado(a)! 🐾
> 
> Ótimo, Bruno! O horário das *8h* está livre para *banho* do *Thor* no dia *07/12*. 🐕
> 
> Posso agendar para você? 😊

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Thor

**Bot (6.0s):**
> Ops, Bruno! Os horários livres para *banho* no dia *07/12* são:
> *11h*, *16h*, *16h30* ou *17h*.
> 
> Quer agendar em um desses? 😊

**Tutor:** 11h

**Bot (4.0s):**
> Ops, Bruno! Parece que *11h* não está mais livre para *banho* do *Thor* no dia *07/12* 😕
> 
> Os horários livres agora são:
> *16h*, *16h30* ou *17h*.
> 
> Qual você prefere? 😊

**Tutor:** 16h

**Bot (2.2s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Thor
> • Quando: segunda, 07/12 às 16:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.9s):**
> Agendado! ✅ segunda, 07/12 às 16:00. Até lá! 🐾

</details>

<details>
<summary>Carla (Mel), pediu 9h, 9 trocas</summary>

**Tutor:** Oi

**Bot (2.0s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Carla

**Bot (2.2s):**
> Prazer, Carla! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.1s):**
> Prontinho, Carla! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Mel na segunda-feira (dia 7) às 9h

**Bot (7.9s):**
> Carla, o pet *Mel* não está cadastrado. Posso cadastrar ele para você agora? 🐶

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Mel

**Bot (6.4s):**
> Confirma o cadastro do pet?
> • Nome: Mel
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.4s):**
> Mel cadastrado(a)! 🐾
> 
> Ótimo! Na segunda-feira (07/12), o horário das *9h* está livre para *banho* do *Mel*. Confirmo o agendamento? 😊

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Mel

**Bot (8.4s):**
> Carla, o horário das *9h* na segunda (07/12) não está mais livre para *banho* do *Mel*. 😢
> 
> Mas tem esses horários livres:
> *08:00, 08:30, 09:30, 10:00, 10:30, 11:00, 14:00, 14:30, 15:00, 15:30, 16:00, 16:30* ou *17:00*.
> 
> Qual você prefere? 😊

**Tutor:** 8h

**Bot (3.0s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Mel
> • Quando: segunda, 07/12 às 08:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.9s):**
> Agendado! ✅ segunda, 07/12 às 08:00. Até lá! 🐾

</details>

<details>
<summary>Diego (Bidu), pediu 9h, 18 trocas</summary>

**Tutor:** Oi

**Bot (2.4s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Diego

**Bot (2.2s):**
> Prazer, Diego! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.4s):**
> Prontinho, Diego! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Bidu na segunda-feira (dia 7) às 9h

**Bot (8.9s):**
> Diego, o pet *Bidu* não está cadastrado aqui. Posso cadastrar ele rapidinho para você? 🐶
> 
> Basta me dizer:
> - Espécie (cachorro/gato/outro)
> - Porte (pequeno/médio/grande)

**Tutor:** Bidu, cachorro

**Bot (5.7s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Bidu, cachorro

**Bot (3.5s):**
> Confirma o cadastro do pet?
> • Nome: Bidu
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.9s):**
> Bidu cadastrado(a)! 🐾
> 
> Ótimo! O horário *09:00* de segunda (07/12) está livre para *banho* do *Bidu*. Confirmo o agendamento? 🐕

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.5s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (4.9s):**
> Diego, esse horário não está livre para *banho* do *Bidu* na segunda (07/12). 😕
> 
> Posso verificar outros horários livres para você? É só me dizer! 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (4.1s):**
> Esse horário não está livre para *banho* do *Bidu* 😕
> 
> Posso verificar outros horários livres para você? É só me dizer! 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (4.4s):**
> Diego, infelizmente não tem horário livre para *banho* do *Bidu* às *09:00* na segunda (07/12). 😕
> 
> Mas tenho esses horários livres no mesmo dia:
> *16:00*, *16:30* ou *17:00*.
> 
> Quer agendar em um desses? 🐾

**Tutor:** 16h

**Bot (4.2s):**
> Diego, esse horário também não está livre para *banho* do *Bidu* às *16:00* 😕
> 
> Os horários livres que tenho para segunda (07/12) são:
> *16:30* ou *17:00*.
> 
> Quer agendar em um desses? 🐾

**Tutor:** 17h

**Bot (3.9s):**
> Diego, infelizmente não tem horário livre para *banho* do *Bidu* às *17:00* na segunda (07/12). 😕
> 
> Os horários livres que tenho para esse dia são:
> *16:30*
> 
> Quer agendar nesse horário? 🐾

**Tutor:** 16h

**Bot (4.1s):**
> Diego, esse horário não está livre para *banho* do *Bidu* às *16:30* 😕
> 
> Posso verificar outros horários livres para você? É só me dizer! 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.7s):**
> Diego, não tem nenhum horário livre para *banho* na segunda (07/12). 😕
> 
> Posso verificar outro dia ou serviço para você? 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.4s):**
> Diego, não tem horário livre para *banho* na segunda (07/12) 😕
> 
> Posso verificar outro dia ou serviço para você? 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.4s):**
> Diego, infelizmente não tem horário livre para *banho* na segunda (07/12) 😕
> 
> Posso verificar outro dia ou serviço para você? 🐾

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.0s):**
> Diego, não tem horário livre para *banho* na segunda (07/12) 😕
> 
> Posso verificar outro dia ou serviço para você? 🐾

</details>

<details>
<summary>Elisa (Luna), pediu 9h, 8 trocas</summary>

**Tutor:** Oi

**Bot (2.6s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Elisa

**Bot (2.2s):**
> Prazer, Elisa! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.0s):**
> Prontinho, Elisa! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Luna na segunda-feira (dia 7) às 9h

**Bot (8.5s):**
> Elisa, parece que a Luna ainda não está cadastrada como pet. Posso cadastrar ela para você agora? 😊
> Basta me dizer a espécie (cachorro, gato ou outro) e o porte (pequeno, médio ou grande).

**Tutor:** Luna, cachorro

**Bot (3.8s):**
> Confirma o cadastro do pet?
> • Nome: Luna
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.2s):**
> Luna cadastrado(a)! 🐾
> 
> Ótimo! O horário das *9h* está livre para *banho* da *Luna* na *segunda (07/12)* 😊
> Posso agendar para você?

**Tutor:** Pode ser às 9h na segunda-feira (dia 7), banho para o Luna

**Bot (4.0s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Luna
> • Quando: segunda, 07/12 às 09:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.1s):**
> Agendado! ✅ segunda, 07/12 às 09:00. Até lá! 🐾

</details>

<details>
<summary>Fabio (Nina), pediu 10h, 18 trocas</summary>

**Tutor:** Oi

**Bot (2.3s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Fabio

**Bot (2.1s):**
> Prazer, Fabio! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.9s):**
> Prontinho, Fabio! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Nina na segunda-feira (dia 7) às 10h

**Bot (4.9s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Quero agendar um banho para o meu cachorro Nina na segunda-feira (dia 7) às 10h

**Bot (9.3s):**
> Ops! Parece que a *Nina* não está cadastrada ainda, Fabio. 😕
> 
> Vou cadastrar ela rapidinho para agendar o banho, beleza? Preciso saber:
> - Espécie: é cachorro mesmo?
> - Porte: pequeno, médio ou grande?

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (6.1s):**
> Estou com uma instabilidade agora 😕 Pode tentar de novo em alguns minutos?

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (5.9s):**
> Confirma o cadastro do pet?
> • Nome: Nina
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (4.8s):**
> Nina cadastrado(a)! 🐾
> 
> Ops! Na segunda (07/12), o horário das *10h* não está mais disponível para banho. 😕
> Os horários livres são:
> *08:00*, *11:00*, *16:00*, *16:30* ou *17:00*.
> 
> Qual você prefere para a *Nina*? 🐶

**Tutor:** 8h

**Bot (4.5s):**
> Ops! O horário das *08:00* também não está mais livre para banho. 😕
> Os horários livres para a *Nina* no dia 07/12 são:
> *11:00*, *16:00*, *16:30* ou *17:00*.
> 
> Qual você prefere? 🐾

**Tutor:** 11h

**Bot (4.1s):**
> Poxa, Fabio! O horário das *11:00* também não está mais livre para banho da *Nina*. 😕
> 
> Os horários livres para ela no dia 07/12 são:
> *16:00*, *16:30* ou *17:00*.
> 
> Qual você prefere? 🐾

**Tutor:** 16h

**Bot (2.5s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Nina
> • Quando: segunda, 07/12 às 16:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.8s):**
> Poxa, esse horário acabou de ser ocupado 😕 Quer que eu veja outros horários?

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (3.6s):**
> Poxa, Fabio! No dia 07/12 (segunda) só tem horário livre para banho da *Nina* às *17:00*.
> 
> Quer que eu agende esse horário? 🐾

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (4.2s):**
> Poxa, Fabio! No dia 07/12 (segunda) só tem horário livre para banho da *Nina* às *17:00*.
> 
> Quer que eu agende esse horário? 🐾

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (3.8s):**
> Poxa, Fabio! No dia 07/12 (segunda) não tem horário livre para *banho* da *Nina* 😕
> 
> Posso ajudar com mais alguma coisa? 😊

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (3.6s):**
> Poxa, Fabio! No dia 07/12 (segunda) não tem horário livre para *banho* da *Nina* 😕
> 
> Posso ajudar com mais alguma coisa? 😊

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (5.1s):**
> Poxa, Fabio! No dia 07/12 (segunda) não tem horário livre para *banho* da *Nina* 😕
> 
> Posso ajudar com mais alguma coisa? 😊

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Nina

**Bot (3.9s):**
> Poxa, Fabio! No dia 07/12 (segunda) não tem horário livre para *banho* da *Nina* 😕
> 
> Posso ajudar com mais alguma coisa? 😊

</details>

<details>
<summary>Gabriela (Zeca), pediu 10h, 8 trocas</summary>

**Tutor:** Oi

**Bot (2.1s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Gabriela

**Bot (1.8s):**
> Prazer, Gabriela! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.3s):**
> Prontinho, Gabriela! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Zeca na segunda-feira (dia 7) às 10h

**Bot (8.5s):**
> Gabriela, o pet *Zeca* não está cadastrado. Posso cadastrar ele para você? 🐶

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Zeca

**Bot (6.2s):**
> Confirma o cadastro do pet?
> • Nome: Zeca
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.4s):**
> Zeca cadastrado(a)! 🐾
> 
> Ótimo! O horário *10:00* está livre para *banho* do *Zeca* na segunda (07/12). Confirmo para você? 🐕

**Tutor:** Pode ser às 10h na segunda-feira (dia 7), banho para o Zeca

**Bot (3.9s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Zeca
> • Quando: segunda, 07/12 às 10:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.4s):**
> Agendado! ✅ segunda, 07/12 às 10:00. Até lá! 🐾

</details>

<details>
<summary>Hugo (Fred), pediu 14h, 10 trocas</summary>

**Tutor:** Oi

**Bot (2.7s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Hugo

**Bot (2.0s):**
> Prazer, Hugo! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.9s):**
> Prontinho, Hugo! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Fred na segunda-feira (dia 7) às 14h

**Bot (9.3s):**
> Hugo, o pet *Fred* não está cadastrado ainda. Posso cadastrar ele rapidinho para você? 🐶
> 
> Basta me dizer:
> - Espécie (*cachorro, gato ou outro*)
> - Porte (*pequeno, médio ou grande*)
> 
> Assim a gente agiliza o agendamento! 😊

**Tutor:** Fred, cachorro

**Bot (8.3s):**
> Poxa, Hugo! O Fred ainda não está cadastrado aqui. Posso cadastrá-lo rapidinho? 🐶
> 
> Basta me dizer:
> - A espécie (cachorro, gato ou outro)
> - O porte (pequeno, médio ou grande)
> 
> Assim a gente agiliza o agendamento! 😊

**Tutor:** Pode ser às 14h na segunda-feira (dia 7), banho para o Fred

**Bot (6.3s):**
> Confirma o cadastro do pet?
> • Nome: Fred
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (5.4s):**
> Fred cadastrado(a)! 🐾
> 
> Ops, Hugo! Na *segunda-feira (07/12)* o horário das *14h* não está livre para *banho* do *Fred*. 😢
> 
> Os horários disponíveis são:
> *08:00 | 11:00 | 16:00 | 16:30 | 17:00*
> 
> Quer agendar em um desses? 🐶

**Tutor:** 8h

**Bot (4.9s):**
> Hugo, os horários livres para *banho* do *Fred* na segunda-feira (07/12) são:
> - *08:00*
> - *11:00*
> - *16:00*
> - *16:30*
> - *17:00*
> 
> Qual você prefere? 😊

**Tutor:** 11h

**Bot (2.3s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Fred
> • Quando: segunda, 07/12 às 11:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.9s):**
> Agendado! ✅ segunda, 07/12 às 11:00. Até lá! 🐾

</details>

<details>
<summary>Iris (Lola), pediu 14h, 8 trocas</summary>

**Tutor:** Oi

**Bot (2.5s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Iris

**Bot (1.8s):**
> Prazer, Iris! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.3s):**
> Prontinho, Iris! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Lola na segunda-feira (dia 7) às 14h

**Bot (9.1s):**
> Iris, antes de agendar o *banho* da *Lola* na segunda (07/12) às 14h, preciso cadastrar ela como pet. Como você descreveria a *Lola*? 🐶
> 
> - Porte: pequeno, médio ou grande?
> - Espécie: cachorro (cão) ou outro?

**Tutor:** Lola, cachorro

**Bot (3.8s):**
> Confirma o cadastro do pet?
> • Nome: Lola
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.5s):**
> Lola cadastrado(a)! 🐾
> 
> Ótimo, Iris! O *banho* da *Lola* no dia 07/12 às 14h está disponível. Vou agendar para você! 🐶💦

**Tutor:** Pode ser às 14h na segunda-feira (dia 7), banho para o Lola

**Bot (4.5s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Lola
> • Quando: segunda, 07/12 às 14:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.5s):**
> Agendado! ✅ segunda, 07/12 às 14:00. Até lá! 🐾

</details>

<details>
<summary>Joel (Toby), pediu 15h, 8 trocas</summary>

**Tutor:** Oi

**Bot (2.8s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Joel

**Bot (2.1s):**
> Prazer, Joel! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.3s):**
> Prontinho, Joel! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Toby na segunda-feira (dia 7) às 15h

**Bot (8.8s):**
> Joel, o pet *Toby* não está cadastrado. Posso cadastrar ele para você? 🐶
> Basta me dizer a espécie (cachorro, gato ou outro) e o porte (pequeno, médio ou grande).

**Tutor:** Toby, cachorro

**Bot (3.8s):**
> Confirma o cadastro do pet?
> • Nome: Toby
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (5.9s):**
> Toby cadastrado(a)! 🐾
> 
> Ótimo, Joel! No dia 07/12, às 15h tem horário livre para *banho* do *Toby*. Posso agendar? 🐕

**Tutor:** Pode ser às 15h na segunda-feira (dia 7), banho para o Toby

**Bot (4.0s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Toby
> • Quando: segunda, 07/12 às 15:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.9s):**
> Agendado! ✅ segunda, 07/12 às 15:00. Até lá! 🐾

</details>


---

## 4ª rodada: o "sim" solto depois de cadastrar o pet (04/12/2026)

**O que se queria saber:** depois que o bot diz "Rex cadastrado(a)! ... Posso agendar para você?", o tutor
real responde só **"sim"** (não reenvia o pedido inteiro, como o meu script fazia nas rodadas 1 a 3).
Esse "sim" solto estava nas pendências do CLAUDE.md ("às vezes vira menu, a IA não sabe o que ele confirma").

**O que mudou no script:** quando o bot responde "cadastrado(a)", o tutor manda só `sim`. Para não misturar
com falta de vaga, 5 tutores pediram segunda (07/12) e 5 pediram terça (08/12), cada um num horário diferente
(8h, 9h, 10h, 14h, 15h). Todo o resto é igual: 10 tutores ao mesmo tempo, IA real, Evolution falsa.

### Resultado

| Item | 4ª rodada |
|---|---|
| "sim" solto depois do pet que deu certo | **10 de 10** |
| Tutores que fecharam o agendamento | **10 de 10** (todos no horário pedido) |
| Mensagens dos tutores / respostas do bot | 82 / 82 |
| Duração | 40,5 s |
| Webhook | 200 em todas. Mediana 1 ms, máx 158 ms |
| Resposta ao tutor | mediana 2,6 s, p90 8,3 s, máx 11,4 s |
| Agendamentos | 10, sem sobreposição, sem duplicidade |
| Banco | íntegro, 0 violação de chave estrangeira |
| Erro HTTP 400 da Mistral | **0** nesta rodada (nas outras: 4, 5 e 7) |
| 429, Traceback, "database is locked", fila de conexões | 0 |
| Resposta barrada pela trava da IA | 1 (a IA tentou de novo; o tutor não viu) |

### Conclusão sobre o ponto 2

Nas 10 conversas, a resposta ao "sim" solto foi sempre o **resumo do agendamento** ("Confirma o agendamento?
• Serviço • Pet • Quando • Valor"), com o serviço, o pet e o horário certos. Nenhuma virou menu e nenhuma
perdeu o contexto. Um segundo "sim" gravou ("Agendado! ✅"). Esse fluxo funcionou mesmo quando o bot terminou a
frase sem pergunta ("Vou agendar para você!", tutor Diego) e mesmo com 10 conversas ao mesmo tempo.

**Limites deste resultado:** o tutor simulado sempre diz exatamente "sim"; conversa curta (o histórico não chegou
perto do limite de 10 mensagens); e o "sim" veio logo depois do pet. O caso ruim da pendência (conversa longa,
com muitos "não" seguidos) **continua sem teste**. Também é uma rodada só: o 0 de erros 400 pode ser sorte,
não prova que o bug sumiu.

### Outra coisa vista nesta rodada

- O bot às vezes **pergunta de novo a espécie e o porte** mesmo depois de o tutor ter dito "Fred, cachorro"
  (Hugo: duas vezes seguidas). Foi a IA, não o código. Resolveu quando o tutor repetiu o pedido, mas um
  tutor real pode se irritar. Não é novo; só não tinha aparecido nos logs.
- "Porte: não informado" continua em todos os cadastros (o tutor não disse o porte).

### Logs completos da 4ª rodada

Os horários agendados: 12-07 08:00, 12-07 09:00, 12-07 10:00, 12-07 14:00, 12-07 15:00, 12-08 08:00, 12-08 09:00, 12-08 10:00, 12-08 14:00, 12-08 15:00.


| Tutor | Dia e horário pedido | Fechou | Mensagens | Agendado | Reenvios do pedido pelo script |
|---|---|---|---|---|---|
| Ana (Rex) | seg 07/12 8h | sim | 8 | segunda, 07/12 às 08:00 | 1 |
| Bruno (Thor) | seg 07/12 9h | sim | 8 | segunda, 07/12 às 09:00 | 0 |
| Carla (Mel) | seg 07/12 10h | sim | 8 | segunda, 07/12 às 10:00 | 0 |
| Diego (Bidu) | seg 07/12 14h | sim | 8 | segunda, 07/12 às 14:00 | 1 |
| Elisa (Luna) | seg 07/12 15h | sim | 8 | segunda, 07/12 às 15:00 | 1 |
| Fabio (Nina) | ter 08/12 8h | sim | 8 | terça, 08/12 às 08:00 | 0 |
| Gabriela (Zeca) | ter 08/12 9h | sim | 8 | terça, 08/12 às 09:00 | 0 |
| Hugo (Fred) | ter 08/12 10h | sim | 10 | terça, 08/12 às 10:00 | 2 |
| Iris (Lola) | ter 08/12 14h | sim | 8 | terça, 08/12 às 14:00 | 0 |
| Joel (Toby) | ter 08/12 15h | sim | 8 | terça, 08/12 às 15:00 | 0 |

<details>
<summary>Ana (Rex), seg 07/12 às 8h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Ana

**Bot (2.1s):**
> Prazer, Ana! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.3s):**
> Prontinho, Ana! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Rex na segunda-feira (dia 7) às 8h

**Bot (7.3s):**
> Ana, o pet *Rex* não está cadastrado ainda. Posso cadastrar ele para você? 🐶

**Tutor:** Pode ser às 8h na segunda-feira (dia 7), banho para o Rex

**Bot (6.9s):**
> Confirma o cadastro do pet?
> • Nome: Rex
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.2s):**
> Rex cadastrado(a)! 🐾
> 
> Ótimo! Na segunda-feira (07/12), o horário das *8h* está livre para *banho* do *Rex*. Posso agendar para você? 😊

**Tutor:** sim

**Bot (3.5s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Rex
> • Quando: segunda, 07/12 às 08:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.0s):**
> Agendado! ✅ segunda, 07/12 às 08:00. Até lá! 🐾

</details>

<details>
<summary>Bruno (Thor), seg 07/12 às 9h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Bruno

**Bot (2.1s):**
> Prazer, Bruno! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.7s):**
> Prontinho, Bruno! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Thor na segunda-feira (dia 7) às 9h

**Bot (9.2s):**
> Ah, Bruno! Antes de agendar, preciso cadastrar o Thor como seu pet. Ele é *cachorro* e de qual *porte*? (pequeno, médio ou grande) 😊

**Tutor:** Thor, cachorro

**Bot (4.0s):**
> Confirma o cadastro do pet?
> • Nome: Thor
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.5s):**
> Thor cadastrado(a)! 🐾
> 
> Ótimo, Bruno! O horário *09:00* do dia *07/12* está livre para *banho* do Thor. 🐶✨
> 
> Posso agendar para você? É só confirmar!

**Tutor:** sim

**Bot (3.3s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Thor
> • Quando: segunda, 07/12 às 09:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.3s):**
> Agendado! ✅ segunda, 07/12 às 09:00. Até lá! 🐾

</details>

<details>
<summary>Carla (Mel), seg 07/12 às 10h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Carla

**Bot (2.0s):**
> Prazer, Carla! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.1s):**
> Prontinho, Carla! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Mel na segunda-feira (dia 7) às 10h

**Bot (8.9s):**
> Carla, o pet *Mel* não está cadastrado. Posso cadastrar ele para você? 🐶
> 
> Basta me dizer:
> - Espécie (*cachorro, gato ou outro*)
> - Porte (*pequeno, médio ou grande*)

**Tutor:** Mel, cachorro

**Bot (3.6s):**
> Confirma o cadastro do pet?
> • Nome: Mel
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.0s):**
> Mel cadastrado(a)! 🐾
> 
> Ótimo, Carla! O horário das *10h* está livre para *banho* do *Mel* na segunda, dia 07/12. 🐕
> 
> Posso agendar para você?

**Tutor:** sim

**Bot (3.5s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Mel
> • Quando: segunda, 07/12 às 10:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.1s):**
> Agendado! ✅ segunda, 07/12 às 10:00. Até lá! 🐾

</details>

<details>
<summary>Diego (Bidu), seg 07/12 às 14h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Diego

**Bot (2.1s):**
> Prazer, Diego! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.6s):**
> Prontinho, Diego! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Bidu na segunda-feira (dia 7) às 14h

**Bot (8.7s):**
> Diego, o horário *14h* está livre para *banho* no dia *07/12* 🐶.
> 
> Mas antes, preciso cadastrar o *Bidu* como pet. Ele é:
> - Cachorro (*cão*)
> - Porte pequeno, médio ou grande?

**Tutor:** Pode ser às 14h na segunda-feira (dia 7), banho para o Bidu

**Bot (3.4s):**
> Confirma o cadastro do pet?
> • Nome: Bidu
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (7.2s):**
> Bidu cadastrado(a)! 🐾
> 
> Ótimo, Diego! O horário *14h* está livre para *banho* do *Bidu* na *segunda-feira (07/12)* 🐶.
> 
> Vou agendar para você!

**Tutor:** sim

**Bot (3.6s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Bidu
> • Quando: segunda, 07/12 às 14:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.2s):**
> Agendado! ✅ segunda, 07/12 às 14:00. Até lá! 🐾

</details>

<details>
<summary>Elisa (Luna), seg 07/12 às 15h</summary>

**Tutor:** Oi

**Bot (2.1s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Elisa

**Bot (2.2s):**
> Prazer, Elisa! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.2s):**
> Prontinho, Elisa! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Luna na segunda-feira (dia 7) às 15h

**Bot (8.5s):**
> Elisa, antes de agendar o banho para a Luna, preciso cadastrar ela no sistema. Posso fazer isso agora? 😊

**Tutor:** Pode ser às 15h na segunda-feira (dia 7), banho para o Luna

**Bot (11.4s):**
> Confirma o cadastro do pet?
> • Nome: Luna
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (5.2s):**
> Luna cadastrado(a)! 🐾
> 
> Ótimo, Elisa! O horário das *15h* está livre para *banho* da Luna no dia *07/12*. Posso agendar para você? 😊

**Tutor:** sim

**Bot (1.8s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Luna
> • Quando: segunda, 07/12 às 15:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.5s):**
> Agendado! ✅ segunda, 07/12 às 15:00. Até lá! 🐾

</details>

<details>
<summary>Fabio (Nina), ter 08/12 às 8h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Fabio

**Bot (2.1s):**
> Prazer, Fabio! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.5s):**
> Prontinho, Fabio! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Nina na terça-feira (dia 8) às 8h

**Bot (8.3s):**
> Ops! O pet *Nina* não está cadastrado. Posso cadastrar ela rapidinho para você? 🐶
> 
> Basta me dizer:
> - Espécie (*cachorro, gato ou outro*)
> - Porte (*pequeno, médio ou grande*)
> 
> Assim a gente agiliza o agendamento! 😊

**Tutor:** Nina, cachorro

**Bot (3.9s):**
> Confirma o cadastro do pet?
> • Nome: Nina
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.9s):**
> Nina cadastrado(a)! 🐾
> 
> Ótimo! No dia 08/12, terça-feira, tem horário disponível para *banho* da *Nina* às 8h. Confirmo o agendamento? 😊

**Tutor:** sim

**Bot (4.8s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Nina
> • Quando: terça, 08/12 às 08:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.9s):**
> Agendado! ✅ terça, 08/12 às 08:00. Até lá! 🐾

</details>

<details>
<summary>Gabriela (Zeca), ter 08/12 às 9h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Gabriela

**Bot (2.1s):**
> Prazer, Gabriela! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.9s):**
> Prontinho, Gabriela! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Zeca na terça-feira (dia 8) às 9h

**Bot (6.6s):**
> Gabriela, o pet *Zeca* não está cadastrado. Posso cadastrá-lo rapidinho? 😊
> Basta me dizer a espécie (cachorro, gato ou outro) e o porte (pequeno, médio ou grande).

**Tutor:** Zeca, cachorro

**Bot (3.4s):**
> Confirma o cadastro do pet?
> • Nome: Zeca
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (5.4s):**
> Zeca cadastrado(a)! 🐾
> 
> Ótimo, Gabriela! O horário *09:00* está livre para *banho* do *Zeca* no dia *08/12*. Posso agendar para você? 😊

**Tutor:** sim

**Bot (2.7s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Zeca
> • Quando: terça, 08/12 às 09:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.8s):**
> Agendado! ✅ terça, 08/12 às 09:00. Até lá! 🐾

</details>

<details>
<summary>Hugo (Fred), ter 08/12 às 10h</summary>

**Tutor:** Oi

**Bot (2.1s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Hugo

**Bot (2.0s):**
> Prazer, Hugo! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.6s):**
> Prontinho, Hugo! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Fred na terça-feira (dia 8) às 10h

**Bot (8.5s):**
> Hugo, antes de agendar o banho do Fred, preciso cadastrar ele como pet. Posso fazer isso agora? 😊
> Basta me dizer:
> - A espécie (cachorro/gato/outro)
> - O porte (pequeno/médio/grande)

**Tutor:** Fred, cachorro

**Bot (8.7s):**
> Fred não está cadastrado ainda, Hugo! Posso cadastrar ele para você? 🐶
> 
> Basta me dizer:
> - Espécie (cachorro/gato/outro)
> - Porte (pequeno/médio/grande)

**Tutor:** Pode ser às 10h na terça-feira (dia 8), banho para o Fred

**Bot (7.6s):**
> Hugo, o horário *10h* está livre para banho no dia *08/12*! 🐶
> Mas antes, preciso cadastrar o Fred como pet. Posso fazer isso agora? 😊
> Basta me dizer:
> - O porte dele (pequeno/médio/grande)

**Tutor:** Pode ser às 10h na terça-feira (dia 8), banho para o Fred

**Bot (2.4s):**
> Confirma o cadastro do pet?
> • Nome: Fred
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (3.5s):**
> Fred cadastrado(a)! 🐾
> 
> Ótimo, Hugo! O horário *10h* está livre para banho do Fred no dia *08/12*. 🐶
> Posso agendar para você?

**Tutor:** sim

**Bot (1.6s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Fred
> • Quando: terça, 08/12 às 10:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (0.5s):**
> Agendado! ✅ terça, 08/12 às 10:00. Até lá! 🐾

</details>

<details>
<summary>Iris (Lola), ter 08/12 às 14h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Iris

**Bot (2.2s):**
> Prazer, Iris! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.7s):**
> Prontinho, Iris! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Lola na terça-feira (dia 8) às 14h

**Bot (8.0s):**
> Ops! A *Lola* não está cadastrada como pet seu. Posso cadastrar ela rapidinho? 🐶
> 
> Basta me dizer:
> - Espécie (*cachorro, gato ou outro*)
> - Porte (*pequeno, médio ou grande*)
> 
> Assim que cadastrar, agendo o banho para terça às 14h! 😊

**Tutor:** Lola, cachorro

**Bot (3.8s):**
> Confirma o cadastro do pet?
> • Nome: Lola
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.5s):**
> Lola cadastrado(a)! 🐾
> 
> Ótimo! O horário das *14h* está livre para o *banho* da *Lola* no dia *08/12*. Posso agendar para você? 😊

**Tutor:** sim

**Bot (3.7s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Lola
> • Quando: terça, 08/12 às 14:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.0s):**
> Agendado! ✅ terça, 08/12 às 14:00. Até lá! 🐾

</details>

<details>
<summary>Joel (Toby), ter 08/12 às 15h</summary>

**Tutor:** Oi

**Bot (2.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Joel

**Bot (2.0s):**
> Prazer, Joel! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (2.1s):**
> Prontinho, Joel! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Toby na terça-feira (dia 8) às 15h

**Bot (9.7s):**
> Joel, o horário *15h* está livre para *banho* no dia *08/12*! 🐶
> 
> Mas antes, preciso cadastrar o *Toby* como seu pet. Posso fazer isso agora? É só me dizer a espécie (cachorro, gato ou outro) e o porte (pequeno, médio ou grande).

**Tutor:** Toby, cachorro

**Bot (3.5s):**
> Confirma o cadastro do pet?
> • Nome: Toby
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.7s):**
> Toby cadastrado(a)! 🐾
> 
> Joel, o horário *15h* está livre para *banho* do *Toby* no dia *08/12*! 🐶
> 
> Posso agendar para você?

**Tutor:** sim

**Bot (3.3s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Toby
> • Quando: terça, 08/12 às 15:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.3s):**
> Agendado! ✅ terça, 08/12 às 15:00. Até lá! 🐾

</details>


---

## 5ª rodada: conferência da versão salva do script (04/12/2026)

Rodei `teste\carga\estresse.py --dois-dias --sim-solto` (10 tutores, segunda 07/12 e terça 08/12) para
confirmar que o script salvo funciona. **Funcionou**: sobe a cópia do banco, a Evolution falsa e o app, dispara
os tutores, mede e limpa.

| Item | 5ª rodada |
|---|---|
| Tutores que fecharam | 9 de 10 |
| Mensagens | 91 / 91 respondidas |
| Duração | 78 s |
| Webhook | 200 em todas. Mediana 5 ms, p95 298 ms, máx 374 ms |
| Resposta ao tutor | mediana 3,4 s, p90 8,9 s, máx 10,9 s |
| Agendamentos / sobreposição / banco | 9 / 0 / íntegro, 0 violação de chave estrangeira |
| Erro 400 da Mistral | 1 (mesma causa: histórico terminando em "assistant") |
| 429, Traceback, "database is locked" | 0 |
| Respostas barradas pela trava da IA | 2 |
| "Sim" solto depois do pet | 10 vezes; 9 levaram ao resumo do agendamento |

### Achado novo: pet duplicado (Gabriela / Zeca)

O único tutor que não fechou (Gabriela, pet Zeca) ficou **com dois pets "Zeca" iguais** e sem conseguir agendar:

1. Depois de "Zeca cadastrado(a)! ... Confirmo o agendamento?", ela respondeu "sim".
2. Em vez do resumo do agendamento, a IA **pediu de novo o cadastro do pet** ("Confirma o cadastro do pet? Zeca...").
3. Com o segundo "sim", o código **cadastrou o Zeca outra vez**.
4. A partir daí o bot só perguntava "Tem dois Zecas, qual deles?" com as opções `1) Zeca (cachorro)` e
   `2) Zeca (cachorro)`, iguais, e o meu script (que repetia "Zeca, cachorro") não saiu do laço.
   Um tutor real poderia responder "1"; **não testei se isso funciona**.

Causa provável: a IA chamou `cadastrar_pet` de novo, e **nada no código impede dois pets com o mesmo nome
para o mesmo tutor** (não achei checagem de duplicidade em `servicos/pets.py`, `ia/ferramentas.py` nem
`schemas.py`). Houve também um erro 400 no meio dessa conversa, o que pode ter confundido a IA, mas não
explica sozinho o segundo cadastro. É um **bug real, pequeno e novo**; entrou no backlog (ver abaixo).

---

## Backlog (decidido em 04/12/2026)

| Item | Situação | Onde está descrito |
|---|---|---|
| **Erro HTTP 400 da Mistral** (histórico terminando em mensagem do bot) | Fica no backlog, não corrigido. Apareceu 4, 5 e 7 vezes nas rodadas 1 a 3 e 0 na 4ª. Correção sugerida: descartar as mensagens do bot que sobram no fim do histórico em `agente.responder`/`montar_mensagens`. Alternativa: gravar a saída antes de enviar (`webhook.py` linhas 58 e 63) | seção "Problema 2" |
| "Sim" solto depois do pet | Funciona em conversa curta (10 de 10). Falta testar em conversa longa | 4ª rodada |
| Bot pergunta de novo espécie/porte | Comportamento da IA, sem trava no código | 4ª rodada |
| Porte "não informado" | Decisão de produto: perguntar o porte ou deixar vazio | informações úteis |
| Dia lotado: o bot não oferece outro dia sozinho | Só pergunta se o tutor quer outro dia | informações úteis |
| Limite de uso da Mistral com muitos clientes | Sem 429 até 10 simultâneos | riscos abertos |
| ~~Pet duplicado~~ (mesmo nome, mesmo tutor) | **CORRIGIDO em 04/12/2026** (ver seção "Correção do pet duplicado"). Falta só um novo teste de carga para ver no bot real | 5ª rodada |
| Desempate "1) Zeca / 2) Zeca" | Opções iguais; falta testar se responder "1" funciona | 5ª rodada |

---

## Correção do pet duplicado (04/12/2026)

- `app/erros.py`: novo erro `PetJaCadastrado`. `app/erros_http.py`: vira **409** no painel.
- `app/servicos/pets.py`: `criar_pet` recusa pet com o mesmo nome do mesmo tutor (só pets **ativos**, sem diferenciar
  maiúsculas e acentos; outro tutor pode ter o mesmo nome). Nova função `buscar_pet_ativo_com_nome`.
- `app/ia/ferramentas.py`: `cadastrar_pet` recusa **antes** do resumo ("O tutor JÁ tem o pet X na lista...") e a IA segue o
  pedido com o pet que já existe. Se o "sim" chegar com o pet já criado, responde "X já está cadastrado(a)! 🐾 Quer agendar
  algum serviço?" e a conversa continua. A mensagem evita a palavra "cadastrado!" porque a trava `aviso_para` a barraria.
- Testes: 12 novos (700 no total). Mutação: **12 mutações, todas mortas**; sha256 dos 4 arquivos igual antes e depois.
- **Não validado ainda** no bot real (WhatsApp) nem em nova rodada de carga. Falta testar se responder "1" no desempate
  de dois pets de mesmo nome funciona (só importa para quem já tem duplicados antigos no banco).


---

## 6ª rodada: 10 tutores, depois da correção do pet duplicado (04/12/2026)

Comando: `estresse.py --dois-dias --sim-solto` (o "usual": 10 tutores, segunda 07/12 e terça 08/12, depois do pet
o tutor responde só "sim"). Rodada feita **depois** da correção do pet duplicado.

| Item | 6ª rodada |
|---|---|
| Tutores que fecharam | **10 de 10** |
| Mensagens | 82 / 82 respondidas |
| Duração | 64 s |
| Webhook | 200 em todas. Mediana 1 ms, p95 225 ms, máx 897 ms |
| Resposta ao tutor | mediana 3,3 s, p90 8,3 s, **máx 33,6 s** (1 caso) |
| Agendamentos / sobreposição / banco | 10 / 0 / íntegro, 0 violação de chave estrangeira |
| "Sim" solto depois do pet | 10 de 10 levaram ao resumo do agendamento |
| Pets duplicados / mensagens de desempate | **0 / 0** |
| Erro 400 da Mistral, 429, Traceback, "database is locked", fila de conexões | 0 |
| Respostas barradas pela trava | 0 |

Sobre os 33,6 s: foi uma única resposta (tutor 0, pedido de agendamento). Como o log não registrou falha do LLM, a
explicação mais provável é a 1ª chamada à Mistral ter estourado o limite de 30 s do app e a 2ª ter dado certo
(o app tenta 2 vezes, com 2 s de pausa). **É uma hipótese; não confirmei.**

Os arquivos brutos estão em `teste/carga/resultados/` (`rodada6_10tutores_*`).
| Tutor | Dia | Pediu | Fechou | Msgs | Agendado | Resposta mais lenta |
|---|---|---|---|---|---|---|
| 0 | seg 07/12 | 8h | sim | 9 | segunda, 07/12 às 08:00 | 33.6 s |
| 1 | ter 08/12 | 8h | sim | 8 | terça, 08/12 às 08:00 | 7.2 s |
| 2 | seg 07/12 | 9h | sim | 8 | segunda, 07/12 às 09:00 | 7.3 s |
| 3 | ter 08/12 | 9h | sim | 8 | terça, 08/12 às 09:00 | 9.1 s |
| 4 | seg 07/12 | 10h | sim | 8 | segunda, 07/12 às 10:00 | 9.1 s |
| 5 | ter 08/12 | 10h | sim | 8 | terça, 08/12 às 10:00 | 8.3 s |
| 6 | seg 07/12 | 11h | sim | 8 | segunda, 07/12 às 11:00 | 10.9 s |
| 7 | ter 08/12 | 11h | sim | 8 | terça, 08/12 às 11:00 | 7.4 s |
| 8 | seg 07/12 | 14h | sim | 8 | segunda, 07/12 às 14:00 | 9.2 s |
| 9 | ter 08/12 | 14h | sim | 9 | terça, 08/12 às 14:00 | 9.8 s |

---

## 7ª rodada: 30 tutores espalhados pela semana seguinte (04/12/2026)

Comando: `estresse.py --tutores 30 --semana --sim-solto`. 30 tutores ao mesmo tempo, 6 por dia útil
(segunda 07/12 a sexta 11/12), cada um num horário diferente do dia (8h, 9h, 10h, 11h, 14h, 15h), IA real.
Sem disputa por vaga: o Banho tem 8 vagas por dia e entraram 6.

| Item | 7ª rodada (30 tutores) | (6ª rodada, 10 tutores) |
|---|---|---|
| Tutores que fecharam | **29 de 30** | 10 de 10 |
| Mensagens enviadas / respondidas | 246 / 244 (243 gravadas no log) | 82 / 82 |
| Duração | 153 s | 64 s |
| Webhook (HTTP) | 200 em todas, mas p95 **2,3 s** e máx **4,3 s** | p95 225 ms, máx 897 ms |
| Resposta ao tutor | mediana **8,6 s**, p90 **19,8 s**, máx **44 s** | mediana 3,3 s, p90 8,3 s |
| Respostas acima de 20 s / de 30 s | 24 / 6 (de 244) | 1 / 1 (de 82) |
| Agendamentos | 29 (6+6+6+5+6 por dia) | 10 |
| Sobreposição / duplicidade / banco | 0 / 0 / íntegro, 0 violação de chave estrangeira | igual |
| Erro 400 da Mistral | 0 | 0 |
| Erro 429 (limite de uso da Mistral) | 0 | 0 |
| "database is locked" | 0 | 0 |
| **Fila de conexões do banco estourou** | **3 vezes** (9 linhas no log; 3 mensagens perdidas ou com a saída sem gravar) | 0 |
| Tracebacks | **3** | 0 |
| Mensagens do tutor sem resposta | **2** | 0 |
| Respostas barradas pela trava da IA | 2 | 0 |
| Pets duplicados | 0 | 0 |
| "Sim" solto depois do pet | 28 de 28 levaram ao resumo | 10 de 10 |

Arquivos brutos em `teste/carga/resultados/` (`rodada7_30tutores_*`), incluindo o log do servidor com os Tracebacks.

### O que deu errado: a fila de conexões do banco (problema novo)

**O que aconteceu:** 3 mensagens falharam por `sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10
reached, connection timed out, timeout 30.00`:

| Onde | O que acontece | Efeito para o tutor |
|---|---|---|
| `webhook.py` linha 53, `registrar_entrada` (2 vezes) | a mensagem do tutor **não foi gravada** e nada foi respondido | o tutor mandou e **ficou sem resposta**. Foi o caso do tutor 13 (Diego): parou logo depois do menu e não agendou |
| `webhook.py` linha 63, `registrar_saida` (1 vez) | a resposta **já tinha sido enviada** ao tutor, mas **não foi gravada** no `mensagens_log` | o tutor recebeu; o histórico da IA fica sem essa mensagem do bot (1 saída a menos: 244 entradas, 243 saídas) |

**Causa (conferida no código e no log):** o pool tem 15 conexões (5 + 10 de overflow, `app/db.py`). Cada mensagem
em andamento mantém uma sessão do banco aberta enquanto a IA pensa, e a IA leva de 3 s a 44 s. Com 30 conversas ao
mesmo tempo há mais mensagens em andamento do que conexões. As que sobram esperam 30 s por uma conexão e depois dão
erro. **O 429 não apareceu: a Mistral não foi o gargalo, o nosso pool de conexões foi.**

**Por que antes parecia ok:** o teste de 30 do início da sessão usava uma IA falsa de 3 s. Com a IA real, mais lenta e
variável, o pool enche. Isso desmente o "simulado 30 sem erro" do CLAUDE.md; **o limite provável hoje é perto de 15 conversas
em andamento ao mesmo tempo** (estimativa a partir do tamanho do pool), não 30.

**Correções possíveis (nenhuma aplicada; decisão sua):**
1. Soltar a conexão antes de chamar a IA (`db.commit()` ou `db.rollback()` antes da chamada). Troca de poucas linhas, mas toca
   `conversa.py`/`agente.py`, que são o coração do bot.
2. Aumentar o pool (`pool_size`/`max_overflow` em `db.py`). Simples, mas só empurra o limite (e o SQLite grava um por vez).
3. Limitar quantas mensagens são processadas ao mesmo tempo (fila). Mais trabalho; protege contra picos maiores.

### Outras observações da 7ª rodada

- **Lentidão com 30 ao mesmo tempo:** a mediana da resposta foi de 3,3 s para 8,6 s. Até respostas que só usam código, sem IA
  (o "Oi" inicial), levaram vários segundos (4,2 s e 7,6 s nos dois casos que olhei), o que aponta para fila no servidor (o limite de 15 conexões, threads, banco) e não só
  para a Mistral. Eu **não medi** a causa exata.
- **O webhook também ficou lento:** de 1 ms (mediana) para p95 de 2,3 s e máximo de 4,3 s. Confira na documentação da Evolution
  (v2.3.7) qual é o tempo-limite que ela espera pelo 200 antes de depender disso com vários celulares ao mesmo tempo.
- **A resposta mais lenta (44 s)** foi o "sim" do cadastro do pet do tutor 9 (grava o pet e chama a IA de novo para continuar o agendamento).
- **Erro 400:** 0 nas rodadas 4, 6 e 7 (0 de 82 + 82 + 244 mensagens). Ele existiu antes (cerca de 4 a 6% nas rodadas 1 a 3), então
  **não dá para dizer que sumiu**; segue no backlog.
- **Pet duplicado:** 0 nas duas rodadas, e nenhuma mensagem de desempate "qual deles?". A correção funcionou no bot real nesses cenários.
- **Custo:** estimativa grosseira, só por contagem de mensagens: cerca de 330 mensagens nas duas rodadas, com até 4 chamadas à
  Mistral cada. O valor real está no painel da Mistral; compare com os US$ 0,13 de antes.

### Tabela por tutor (30)
| Tutor | Dia | Pediu | Fechou | Msgs | Agendado | Resposta mais lenta |
|---|---|---|---|---|---|---|
| 0 | seg 07/12 | 8h | sim | 8 | segunda, 07/12 às 08:00 | 17.9 s |
| 1 | ter 08/12 | 8h | sim | 8 | terça, 08/12 às 08:00 | 17.5 s |
| 2 | qua 09/12 | 8h | sim | 8 | quarta, 09/12 às 08:00 | 23.8 s |
| 3 | qui 10/12 | 8h | sim | 8 | quinta, 10/12 às 08:00 | 14.2 s |
| 4 | sex 11/12 | 8h | sim | 10 | sexta, 11/12 às 08:00 | 38.0 s |
| 5 | seg 07/12 | 9h | sim | 8 | segunda, 07/12 às 09:00 | 24.3 s |
| 6 | ter 08/12 | 9h | sim | 8 | terça, 08/12 às 09:00 | 21.2 s |
| 7 | qua 09/12 | 9h | sim | 8 | quarta, 09/12 às 09:00 | 38.1 s |
| 8 | qui 10/12 | 9h | sim | 8 | quinta, 10/12 às 09:00 | 18.7 s |
| 9 | sex 11/12 | 9h | sim | 8 | sexta, 11/12 às 09:00 | 44.0 s |
| 10 | seg 07/12 | 10h | sim | 10 | segunda, 07/12 às 10:00 | 22.4 s |
| 11 | ter 08/12 | 10h | sim | 8 | terça, 08/12 às 10:00 | 19.6 s |
| 12 | qua 09/12 | 10h | sim | 10 | quarta, 09/12 às 10:00 | 8.3 s |
| 13 | qui 10/12 | 10h | **não** | 4 | — | 7.6 s |
| 14 | sex 11/12 | 10h | sim | 9 | sexta, 11/12 às 10:00 | 27.7 s |
| 15 | seg 07/12 | 11h | sim | 8 | segunda, 07/12 às 11:00 | 29.7 s |
| 16 | ter 08/12 | 11h | sim | 8 | terça, 08/12 às 11:00 | 26.8 s |
| 17 | qua 09/12 | 11h | sim | 7 | quarta, 09/12 às 11:00 | 31.1 s |
| 18 | qui 10/12 | 11h | sim | 8 | quinta, 10/12 às 11:00 | 29.7 s |
| 19 | sex 11/12 | 11h | sim | 8 | sexta, 11/12 às 11:00 | 16.5 s |
| 20 | seg 07/12 | 14h | sim | 8 | segunda, 07/12 às 14:00 | 18.6 s |
| 21 | ter 08/12 | 14h | sim | 8 | terça, 08/12 às 14:00 | 16.6 s |
| 22 | qua 09/12 | 14h | sim | 9 | quarta, 09/12 às 14:00 | 21.9 s |
| 23 | qui 10/12 | 14h | sim | 8 | quinta, 10/12 às 14:00 | 25.8 s |
| 24 | sex 11/12 | 14h | sim | 8 | sexta, 11/12 às 14:00 | 15.8 s |
| 25 | seg 07/12 | 15h | sim | 10 | segunda, 07/12 às 15:00 | 31.1 s |
| 26 | ter 08/12 | 15h | sim | 8 | terça, 08/12 às 15:00 | 24.5 s |
| 27 | qua 09/12 | 15h | sim | 9 | quarta, 09/12 às 15:00 | 23.1 s |
| 28 | qui 10/12 | 15h | sim | 8 | quinta, 10/12 às 15:00 | 32.1 s |
| 29 | sex 11/12 | 15h | sim | 8 | sexta, 11/12 às 15:00 | 19.8 s |
### Conversa do tutor 13 (mensagem perdida)

O tutor 13 (Diego, quinta 10/12, 10h) mandou o pedido de banho e **não recebeu resposta**. O log do servidor mostra o estouro da fila
de conexões ao gravar a mensagem. O script esperou e desistiu (`sem_resposta`).
<details>
<summary>Tutor 13: parou depois do menu (pedido perdido)</summary>

**Tutor:** Oi

**Bot (7.6s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Diego

**Bot (3.5s):**
> Prazer, Diego! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (6.3s):**
> Prontinho, Diego! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

</details>
<details>
<summary>Tutor 9: concluiu, mas com resposta de 44 s no cadastro do pet</summary>

**Tutor:** Oi

**Bot (4.2s):**
> Olá! 👋 Eu sou o atendente virtual da VetFlow. Como você se chama?

**Tutor:** Joel

**Bot (6.0s):**
> Prazer, Joel! Para te atender, a VetFlow guarda seu nome, seu telefone e os dados dos seus pets, só para agendamentos e avisos.
> 
> Você autoriza? Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (4.9s):**
> Prontinho, Joel! 🐾
> 
> Posso ajudar com:
> 1) Serviços e preços
> 2) Horários livres
> 3) Agendar
> 4) Meus agendamentos
> 5) Cancelar um agendamento
> 6) Cadastrar um pet
> 7) Comprar ração, areia e higiene (entrega ou retirada)
> 8) Recompra automática
> 9) Meus pedidos
> 10) Endereço, horário e contato da clínica
> 
> É só me dizer o que precisa 🙂

**Tutor:** Quero agendar um banho para o meu cachorro Toby na sexta-feira (dia 11) às 9h

**Bot (15.8s):**
> Joel, o horário *09:00* no dia *11/12* está livre para banho! 🐶
> 
> Mas antes, preciso cadastrar o seu pet *Toby* para agendar. Como ele é?
> - Porte: pequeno, médio ou grande?
> - Espécie: cachorro (cão) ou outro?

**Tutor:** Toby, cachorro

**Bot (12.3s):**
> Confirma o cadastro do pet?
> • Nome: Toby
> • Espécie: cão
> • Porte: não informado
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (44.0s):**
> Toby cadastrado(a)! 🐾
> 
> Ótimo, Joel! No dia *11/12* tem horário livre para banho do *Toby* às *09:00*. Confirmo o agendamento? 😊

**Tutor:** sim

**Bot (6.7s):**
> Confirma o agendamento?
> • Serviço: Banho
> • Pet: Toby
> • Quando: sexta, 11/12 às 09:00
> • Valor: R$ 70,00
> 
> Responda somente *sim* ou *não*.

**Tutor:** sim

**Bot (1.6s):**
> Agendado! ✅ sexta, 11/12 às 09:00. Até lá! 🐾

</details>

### Veredito atualizado para a apresentação

| Cenário | Situação |
|---|---|
| Até ~10 pessoas mandando mensagem ao mesmo tempo | **Seguro.** 10 de 10 fecharam, sem erro de banco, sem duplicidade (6ª rodada) |
| 10 a 15 ao mesmo tempo | **Provavelmente seguro**, mas não testei exatamente isso. O limite é o pool de 15 conexões |
| ~30 ao mesmo tempo | **Não é seguro sem correção:** 3 mensagens perdidas ou sem gravar e respostas de até 44 s |
| Mostrar o QR code a uma plateia | Peça para mandarem **uma mensagem por vez** no início e **evite 30 pessoas no mesmo segundo** |

### Backlog atualizado

| Item | Situação |
|---|---|
| **Pool de conexões estoura com 30 conversas** (mensagem perdida, saída não gravada) | **No backlog por decisão de 04/12/2026, não corrigido.** Correção sugerida: soltar a conexão antes de chamar a IA (opção 1 acima) |
| Lentidão com 30 ao mesmo tempo (mediana 8,6 s, máx 44 s) | Novo; causa exata não medida |
| Erro HTTP 400 da Mistral | Segue no backlog; 0 ocorrências nas rodadas 4, 6 e 7 |
| Desempate "1) Zeca / 2) Zeca" | Só importa para pets duplicados antigos; não testado |


---

## 8ª e 9ª rodadas: 20 e 25 tutores, para achar um meio-termo seguro (04/12/2026)

Pedido: com a fila de conexões estourando em 30, medir **20** e **25** para ter uma base teórica do limite. **Nada foi
corrigido antes das rodadas** (o pool continua com 15 conexões). Comandos: `estresse.py --tutores 20 --semana --sim-solto`
e `estresse.py --tutores 25 --semana --sim-solto` (segunda 07/12 a sexta 11/12, horários distintos por dia, IA real).
Arquivos brutos em `teste/carga/resultados/` (`rodada_20tutores_*`, `rodada_25tutores_*`).

### Comparação das quatro cargas (uma rodada de cada)

| Item | 10 tutores | 20 tutores | 25 tutores | 30 tutores |
|---|---|---|---|---|
| Tutores que fecharam | 10 de 10 | **20 de 20** | **25 de 25** | 29 de 30 |
| Mensagens enviadas | 82 | 170 | 203 | 246 |
| Mensagens respondidas | 82 | 170 | 203 | 244 |
| Duração total | 64 s | 87 s | 90 s | 153 s |
| Resposta ao tutor, mediana | 3,3 s | 5,0 s | 7,2 s | 8,6 s |
| Resposta ao tutor, p90 | 8,3 s | 13,4 s | 18,5 s | 19,8 s |
| Resposta ao tutor, máximo | 33,6 s | 27,1 s | 29,7 s | 44,0 s |
| Respostas acima de 20 s | 1 (1%) | 7 (4%) | 15 (7%) | 24 (10%) |
| Respostas acima de 30 s | 1 | 0 | 0 | 6 |
| Webhook (HTTP), p95 | 225 ms | 171 ms | 519 ms | 2.302 ms |
| Webhook (HTTP), máximo | 897 ms | 1.520 ms | 3.448 ms | 4.252 ms |
| **Fila de conexões do banco estourou** | 0 | **0** | **0** | **3 vezes** |
| Mensagens perdidas / saída sem gravar | 0 | 0 | 0 | 2 / 1 |
| Tracebacks | 0 | 0 | 0 | 3 |
| Erro 400 da Mistral (bug do histórico) | 0 | 2 | 0 | 0 |
| Erro 429 (limite de uso da Mistral) | 0 | 0 | 0 | 0 |
| "database is locked" | 0 | 0 | 0 | 0 |
| Respostas barradas pela trava da IA | 0 | 5 | 4 | 2 |
| Sobreposição / duplicidade de agendamento | 0 | 0 | 0 | 0 |
| Pets duplicados | 0 | 0 | 0 | 0 |
| Banco (integridade / chaves estrangeiras) | ok / 0 | ok / 0 | ok / 0 | ok / 0 |
| "Sim" solto depois do pet | 10 de 10 | 19 de 19 | 25 de 25 | 28 de 28 |

### O que os números mostram

- **O tempo de resposta cresce de forma contínua** com o número de conversas ao mesmo tempo: mediana de 3,3 s (10) para 5,0 s
  (20), 7,2 s (25) e 8,6 s (30). Respostas acima de 20 s sobem de 1% para 4%, 7% e 10%.
- **O webhook só piora de verdade em 25 e 30** (p95 de 519 ms e de 2,3 s). Com 20 ele ficou como com 10.
- **A fila de conexões só estourou em 30.** Em 20 e 25 não houve nenhum estouro, nenhuma mensagem perdida e nenhum Traceback.
  Isso **não prova** que 25 é seguro: foi **uma rodada de cada**, e o estouro depende de quantas mensagens por acaso
  ficam em andamento no mesmo instante (o pool tem 15). Com outra sorte, 25 poderia ter estourado.
- **Nada deu 429:** a Mistral não foi o gargalo em nenhuma carga até 30.
- **Os 2 erros 400 da rodada de 20** foram o bug conhecido do backlog (histórico terminando em mensagem do bot, logo depois de
  "cadastrado(a)!", porque o script responde "sim" na hora). Os tutores viram "instabilidade" 3 vezes (2 no log do servidor)
  e repetiram a mensagem. Em 25 e 30 não apareceu: depende de timing, por isso **não se pode dizer que sumiu**.
- **O teste é mais duro que a vida real.** Cada tutor simulado responde assim que o bot responde, sem pausa para digitar. Pessoas
  de verdade levam alguns segundos entre mensagens; por isso, **30 tutores simulados correspondem a bem mais do que 30 pessoas reais
  conversando**, e o número de mensagens realmente em andamento ao mesmo tempo é menor.

### Meio-termo seguro (base teórica)

| Faixa de conversas em andamento ao mesmo tempo | Avaliação | Base |
|---|---|---|
| **Até ~20** | **Segura**: todos fecharam, sem estouro de fila, sem mensagem perdida, resposta mediana de até 5 s | rodadas de 10 e de 20 |
| **21 a 25** | **Funciona, mas sem folga**: todos fecharam, porém respostas de 7 s (mediana) e 7% acima de 20 s; o webhook já ficou lento | rodada de 25 (uma só) |
| **A partir de ~30** | **Não segura sem correção**: fila de conexões estoura, mensagens se perdem, respostas de até 44 s | rodada de 30 |

**Valor sugerido como teto de trabalho: cerca de 20 conversas ao mesmo tempo** (o pool de 15 mais uma folga, já que
nem todas as mensagens estão em andamento no mesmo instante). Para a apresentação, esse número é muito acima do que uma plateia
costuma gerar, já que pessoas reais digitam devagar. Se um dia precisar de mais, corrija primeiro a causa: soltar a conexão
antes de chamar a IA (ver 7ª rodada).

**Limites desta conclusão:** uma rodada por carga; a ordem e o tempo das mensagens mudam de uma rodada para outra; IA real com
latência variável; Evolution e WhatsApp reais não foram testados; e os cenários são todos de agendar banho.

### Custo (informado pelo usuário no painel da Mistral)

| Momento | Gasto acumulado no mês | Mensagens do período | Custo do período | Por mensagem |
|---|---|---|---|---|
| Antes das rodadas 6 e 7 | US$ 0,13 | (tudo desde o dia 01, inclui o desenvolvimento) | — | — |
| Depois das rodadas 6 (10) e 7 (30) | US$ 0,18 | 328 | US$ 0,05 | ~US$ 0,00015 |
| Depois das rodadas 8 (20) e 9 (25) | **US$ 0,24** | 373 | US$ 0,06 | ~US$ 0,00016 |

Os US$ 0,24 acumulados são **1,6% do teto de US$ 15/mês**. O custo por mensagem ficou estável em cerca de
US$ 0,00015 a 0,00016, e a estimativa feita antes da rodada (US$ 0,06) bateu com o valor real. Com esse custo, uma demonstração de
100 mensagens custaria cerca de US$ 0,016, e as 1.200 mensagens de um teste como o de 30 tutores repetido várias vezes, cerca de US$ 0,19.
(Contas feitas sobre os valores informados; o painel da Mistral arredonda.)

---

## 10ª a 14ª rodadas: o mesmo teste na TV Box (04/12/2026)

Teste feito pelo Eduardo no servidor real do projeto (TV Box rk322x, commit `127c264`), com `teste/carga/estresse.py
--sim-solto` (mais `--dois-dias` para 10 tutores e `--semana` para 20, 25 e 30). Como nas rodadas do PC: **cópia do banco**,
Evolution falsa (portas 8002 e 8003) e **IA real (Mistral)**. O `vetflow.db` real não foi tocado e o serviço real ficou ativo o
tempo todo. Uma rodada de cada carga, exceto a de 30, feita duas vezes. Os JSONs e logs de cada rodada ficaram na pasta
`testes-carga-caixa-2026-12-04` da própria caixa (não estão neste repositório). Os números abaixo foram passados pelo Eduardo;
**eu não os conferi nos arquivos brutos.**

### Resultados (PC x caixa)

| Item | 10 | 20 | 25 | 30 (rodada 1) | 30 (rodada 2) |
|---|---|---|---|---|---|
| Fecharam o agendamento (PC) | 10/10 | 20/20 | 25/25 | 29/30 | – |
| **Fecharam o agendamento (caixa)** | 10/10 | 20/20 | 25/25 | **30/30** | **30/30** |
| Mensagens enviadas (caixa) | 87 | 170 | 213 | 245 | 254 |
| Mensagens perdidas ou sem resposta (caixa) | 0 | 0 | 0 | 0 | 0 |
| Fila de conexões do banco estourou (PC / caixa) | 0 / 0 | 0 / 0 | 0 / 0 | 3 / 0 | 3 / 0 |
| Duração (PC / caixa) | 64 / 28 s | 87 / 53 s | 90 / 67 s | 153 / 75 s | 153 / 85 s |
| Vazão em mensagens por minuto (PC / caixa) | 77 / 189 | 118 / 194 | 135 / 191 | 97 / 197 | 97 / 179 |
| Resposta ao tutor, mediana (PC / caixa) | 3,3 / 2,3 s | 5,0 / 4,1 s | 7,2 / 5,4 s | 8,6 / 7,2 s | 8,6 / 7,8 s |
| Resposta ao tutor, p90 (PC / caixa) | 8,3 / 5,4 s | 13,4 / 9,1 s | 18,5 / 10,5 s | 19,8 / 13,5 s | 19,8 / 15,7 s |
| Resposta ao tutor, máximo (PC / caixa) | 34 / 8 s | 27 / 16 s | 30 / 51 s | 44 / 25 s | 44 / 33 s |
| Webhook, mediana (PC / caixa) | 1 / 103 ms | 3,5 / 229 ms | 1 / 264 ms | 5 / 280 ms | 5 / 335 ms |
| Webhook, p95 (PC / caixa) | 225 / 427 ms | 171 / 839 ms | 519 / 909 ms | 2302 / 1108 ms | 2302 / 1360 ms |
| Erro 400 da Mistral (caixa) | 2 | 0 | 2 | 0 | 0 |

O PC teve uma rodada só de 30 tutores; por isso a coluna do PC se repete nas duas colunas de 30.

Nas duas máquinas, em todas as rodadas, deu **zero** em: respostas HTTP diferentes de 200, "database is locked", erro 429,
sobreposição de agendamento, mesmo profissional no mesmo horário, tutor com mais de um agendamento, violação de chave
estrangeira e conversa parada fora da etapa "livre". A integridade do banco ficou "ok".

### Conclusões

- **A caixa aguenta a mesma carga que o PC.** De 10 a 30 tutores simultâneos: nenhuma mensagem nem agendamento perdido, banco íntegro.
- **Fila de conexões:** no PC estourou com 30 tutores; na caixa não estourou nas duas rodadas de 30. Como foram só duas rodadas,
  **não dá para dizer que o limite subiu**. O backlog dessa correção continua valendo.
- **Vazão da caixa constante** (cerca de 180 a 197 mensagens por minuto em todas as rodadas), sem a queda que o PC teve com 30.
  Isso sugere que o limite está no ritmo da IA (Mistral) e não na caixa.
- **Mais rápida no total:** provavelmente porque a Mistral estava mais rápida agora do que quando o PC foi testado, e não porque
  a caixa seja mais forte.
- **Webhook mais lento na caixa** (100 a 335 ms de mediana, contra 1 a 5 ms no PC), esperado num processador de TV Box. Continua
  longe de causar timeout.
- **Pontos de atenção:** o erro 400 da Mistral (bug do histórico, no backlog) apareceu 2 vezes na rodada de 10 e 2 na de 25; e com
  25 tutores a resposta máxima foi de 51 s, contra 30 s no PC (causa não investigada).
- **Recursos da caixa:** pico de cerca de 265 MB de RAM em uso, load até 3,6 e 71 °C, sem falta de memória e sem travar.
- **Custo:** 5 rodadas com a Mistral real (85 tutores nas quatro primeiras mais 30 na segunda de 30, 115 conversas no total).
  Conferir o valor real no painel da Mistral.
