"""
Teste de carga/estresse do VetFlow: vários tutores falando com o webhook AO MESMO TEMPO e agendando um banho.

Como rodar (na raiz do projeto, com o venv):
    .venv\\Scripts\\python.exe teste\\carga\\estresse.py
    .venv\\Scripts\\python.exe teste\\carga\\estresse.py --tutores 30 --dois-dias
    .venv\\Scripts\\python.exe teste\\carga\\estresse.py --sim-solto
    .venv\\Scripts\\python.exe teste\\carga\\estresse.py --tutores 30 --semana --sim-solto

O que o script faz:
- Copia o vetflow.db para uma pasta temporária e apaga da CÓPIA os clientes e agendamentos.
  O banco real nunca é alterado.
- Sobe uma "Evolution" falsa (porta 8003): recebe o sendText no lugar da Evolution real.
  Nenhuma mensagem sai para o WhatsApp.
- Sobe o app (porta 8002, 1 worker, agendador desligado) apontando para a cópia do banco.
- Dispara N tutores ao mesmo tempo no POST /webhook/evolution (payload messages.upsert).
- A IA é a REAL (Mistral, chave do .env): gasta uso da chave (até 4 chamadas por mensagem).
- No fim imprime as métricas, guarda resultado/conversas/log numa pasta temporária e apaga a cópia do banco.
"""
import argparse
import json
import os
import queue
import re
import secrets
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[2]
PASTA_SAIDA = Path(tempfile.gettempdir()) / "vetflow_carga"
PASTA_SAIDA.mkdir(exist_ok=True)
BANCO = PASTA_SAIDA / "estresse.db"
LOG = PASTA_SAIDA / "estresse_servidor.log"
RESULTADO = PASTA_SAIDA / "estresse_resultado.json"
CONVERSAS = PASTA_SAIDA / "estresse_conversas.json"
DIAG_400 = PASTA_SAIDA / "diag_400.jsonl"
PORTA_APP, PORTA_FAKE = 8002, 8003
PRAZO_TOTAL = 540  # segundos para todos terminarem

NOMES = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fabio", "Gabriela", "Hugo", "Iris", "Joel"]
PETS = ["Rex", "Thor", "Mel", "Bidu", "Luna", "Nina", "Zeca", "Fred", "Lola", "Toby"]
HORAS = [8, 9, 10, 11, 14, 15, 16, 17]  # as 8 vagas de Banho (60 min) de um dia útil
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira"]

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--tutores", type=int, default=10, help="quantos tutores ao mesmo tempo (padrão 10)")
parser.add_argument("--dois-dias", action="store_true",
                    help="metade pede a próxima segunda, metade a terça (menos disputa por vaga)")
parser.add_argument("--semana", action="store_true",
                    help="espalha os tutores de segunda a sexta da semana seguinte (ideal para 30 tutores)")
parser.add_argument("--sim-solto", action="store_true",
                    help="depois do 'pet cadastrado' o tutor responde só 'sim' (padrão: reenvia o pedido)")
args = parser.parse_args()
N = args.tutores
TELEFONES = [f"5511988{i:06d}" for i in range(N)]  # só existem aqui; nada é enviado a ninguém


def proximo_dia(indice_dia_semana: int) -> date:
    """Próxima segunda (0), terça (1)... com pelo menos 3 dias de folga (antecedência mínima da agenda)."""
    d = date.today() + timedelta(days=3)
    while d.weekday() != indice_dia_semana:
        d += timedelta(days=1)
    return d


if args.semana:
    DIAS = [proximo_dia(i) for i in range(5)]  # segunda a sexta
elif args.dois_dias:
    DIAS = [proximo_dia(0), proximo_dia(1)]
else:
    DIAS = [proximo_dia(0)]


def dia_do_tutor(i: int) -> date:
    return DIAS[i % len(DIAS)]


def hora_do_tutor(i: int) -> int:
    """Com 1 dia e mais de 8 tutores, as horas se repetem de propósito (conflito de vaga)."""
    return HORAS[(i // len(DIAS)) % len(HORAS)]


# ---------- 1. banco: cópia sem os clientes reais ----------
for sufixo in ("", "-wal", "-shm"):
    if Path(str(BANCO) + sufixo).exists():
        Path(str(BANCO) + sufixo).unlink()
origem = sqlite3.connect(RAIZ / "vetflow.db")
destino = sqlite3.connect(BANCO)
origem.backup(destino)
origem.close()
destino.execute("pragma foreign_keys=ON")
with destino:
    for tabela in ("agendamentos", "pedidos", "conversas", "mensagens_log", "clientes"):
        destino.execute(f"delete from {tabela}")  # clientes apaga pets/enderecos/recorrencias em cascata
destino.close()
print(f"banco de teste pronto (cópia sem clientes) | tutores: {N} | dias: {[d.isoformat() for d in DIAS]}")


# ---------- 2. Evolution falsa ----------
respostas: dict[str, queue.Queue] = {tel: queue.Queue() for tel in TELEFONES}


class EvolutionFalsa(BaseHTTPRequestHandler):
    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length", 0))
        corpo = json.loads(self.rfile.read(tamanho) or b"{}")
        if "/message/sendText/" in self.path and corpo.get("number") in respostas:
            respostas[corpo["number"]].put((time.time(), corpo["text"]))
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


fake = ThreadingHTTPServer(("127.0.0.1", PORTA_FAKE), EvolutionFalsa)
threading.Thread(target=fake.serve_forever, daemon=True).start()


# ---------- 3. servidor do app (1 worker, como na apresentação) ----------
TOKEN = secrets.token_urlsafe(30)
env = dict(os.environ)
env.update({
    "DATABASE_URL": "sqlite:///" + str(BANCO).replace("\\", "/"),
    "WEBHOOK_TOKEN": TOKEN,
    "JWT_SEGREDO": secrets.token_urlsafe(40),
    "EVOLUTION_API_URL": f"http://127.0.0.1:{PORTA_FAKE}",
    "EVOLUTION_API_KEY": "chave-falsa",
    "EVOLUTION_INSTANCIA_NOME": "vetflow",
    "AGENDADOR_ATIVO": "false",
    "PYTHONUNBUFFERED": "1",
    "PYTHONIOENCODING": "utf-8",
    "DIAG_LOG": str(DIAG_400),
    "PORTA_APP": str(PORTA_APP),
})
log = open(LOG, "w", encoding="utf-8")
servidor = subprocess.Popen(
    [sys.executable, str(Path(__file__).with_name("diag_servidor.py"))],
    cwd=RAIZ, env=env, stdout=log, stderr=subprocess.STDOUT,
)
URL = f"http://127.0.0.1:{PORTA_APP}"
for _ in range(60):
    try:
        if httpx.get(URL + "/docs", timeout=2).status_code == 200:
            break
    except httpx.HTTPError:
        time.sleep(1)
else:
    servidor.terminate()
    sys.exit("servidor de teste nao subiu")
print(f"servidor de teste no ar (porta {PORTA_APP}, banco cópia, Evolution falsa, IA real)")


# ---------- 4. os tutores ----------
resultados = [None] * N
barreira = threading.Barrier(N)
prazo = time.time() + PRAZO_TOTAL


def tutor(i: int) -> None:
    tel, nome, pet = TELEFONES[i], NOMES[i % len(NOMES)], PETS[i % len(PETS)]
    hora, d = hora_do_tutor(i), dia_do_tutor(i)
    dia = f"{DIAS_SEMANA[d.weekday()]} (dia {d.day})"
    r = {"i": i, "hora_pedida": hora, "dia": d.isoformat(), "sucesso": False, "turnos": 0, "web_ms": [],
         "resp_s": [], "http": [], "instabilidade": 0, "inesperadas": 0, "sem_resposta": 0, "agendado": None,
         "ultima": "", "conflito": False, "sim_solto": 0, "conversa": []}
    resultados[i] = r
    cli = httpx.Client(timeout=30)
    contador = {"n": 0}

    def enviar(texto: str) -> str | None:
        """Manda uma mensagem ao webhook e espera a resposta chegar na Evolution falsa."""
        contador["n"] += 1
        corpo = {"event": "messages.upsert", "instance": "vetflow", "data": {
            "key": {"id": f"SIM{i}-{contador['n']}-{secrets.token_hex(5)}", "remoteJid": f"{tel}@s.whatsapp.net",
                    "fromMe": False},
            "pushName": "Teste", "messageType": "conversation", "message": {"conversation": texto}}}
        t0 = time.time()
        try:
            resp = cli.post(URL + "/webhook/evolution", json=corpo, headers={"apikey": TOKEN})
            r["http"].append(resp.status_code)
        except httpx.HTTPError as erro:
            r["http"].append(type(erro).__name__)
            return None
        r["web_ms"].append(round((time.time() - t0) * 1000))
        r["turnos"] += 1
        try:
            t1, texto_bot = respostas[tel].get(timeout=max(5, min(120, prazo - time.time())))
        except queue.Empty:
            r["sem_resposta"] += 1
            return None
        r["resp_s"].append(round(t1 - t0, 1))
        r["ultima"] = texto_bot
        r["conversa"].append(["tutor", texto])
        r["conversa"].append(["bot", texto_bot, round(t1 - t0, 1)])
        return texto_bot

    barreira.wait()  # todos começam no mesmo instante
    bot = enviar("Oi")
    if bot is None:
        return
    bot = enviar(nome)
    if bot and "Posso te chamar" in bot:
        bot = enviar("sim")
    bot = enviar("sim")  # consentimento LGPD
    hora_atual = [hora]
    ultimo_pedido = f"Quero agendar um banho para o meu cachorro {pet} na {dia} às {hora}h"
    bot = enviar(ultimo_pedido)
    for _ in range(14):
        if bot is None or time.time() > prazo:
            break
        baixo = bot.lower()
        if "agendado!" in baixo:
            r["sucesso"] = True
            achou = re.search(r"Agendado! ✅ (.*?)\. Até", bot)
            r["agendado"] = achou.group(1) if achou else "?"
            break
        if "instabilidade" in baixo:
            r["instabilidade"] += 1
            if r["instabilidade"] > 3:
                break
            bot = enviar(ultimo_pedido)
            continue
        horarios = [h for h in re.findall(r"\b(\d{1,2})(?::\d{2}|h)", bot) if int(h) != hora_atual[0]]
        if "confirma o cadastro do pet" in baixo or "confirma o agendamento" in baixo or "responda somente" in baixo:
            bot = enviar("sim")
        elif args.sim_solto and "cadastrado(a)" in baixo:
            r["sim_solto"] += 1  # pessoa de verdade: responde só "sim" e não repete o pedido
            bot = enviar("sim")
        elif horarios and ("ocupad" in baixo or "não está livre" in baixo or "não tem" in baixo or "livres" in baixo
                           or "disponíve" in baixo):
            r["conflito"] = True
            hora_atual[0] = int(horarios[0])
            ultimo_pedido = f"{int(horarios[0])}h"
            bot = enviar(ultimo_pedido)
        elif "pet" in baixo and ("nome" in baixo or "espécie" in baixo or "qual" in baixo):
            ultimo_pedido = f"{pet}, cachorro"
            bot = enviar(ultimo_pedido)
        else:
            r["inesperadas"] += 1  # o script não entendeu o bot: repete o pedido
            ultimo_pedido = f"Pode ser às {hora}h na {dia}, banho para o {pet}"
            bot = enviar(ultimo_pedido)


t_inicio = time.time()
threads = [threading.Thread(target=tutor, args=(i,)) for i in range(N)]
[t.start() for t in threads]
[t.join() for t in threads]
duracao = time.time() - t_inicio
time.sleep(8)  # espera mensagens "sobrando" (respostas que ninguém pediu)
sobras = sum(q.qsize() for q in respostas.values())

# ---------- 5. banco depois do teste ----------
banco = sqlite3.connect(f"file:{BANCO}?mode=ro", uri=True)
q = lambda sql: banco.execute(sql).fetchall()
db = {
    "clientes": q("select count(*) from clientes")[0][0],
    "pets": q("select count(*) from pets")[0][0],
    "agendamentos": q("select count(*) from agendamentos")[0][0],
    "agendamentos_por_status": q("select status, count(*) from agendamentos group by status"),
    "mensagens_entrada": q("select count(*) from mensagens_log where direcao='entrada'")[0][0],
    "mensagens_saida": q("select count(*) from mensagens_log where direcao='saida'")[0][0],
    "etapas": q("select etapa, count(*) from conversas group by etapa"),
    "mesmo_prof_e_hora": q("select count(*) from (select profissional_id, data_hora_inicio from agendamentos "
                           "where status='agendado' group by 1,2 having count(*)>1)")[0][0],
    "sobreposicoes_mesmo_profissional": q(
        "select count(*) from agendamentos a join agendamentos b on a.profissional_id=b.profissional_id "
        "and a.id<b.id and a.status='agendado' and b.status='agendado' "
        "and a.data_hora_inicio < b.data_hora_fim and b.data_hora_inicio < a.data_hora_fim")[0][0],
    "cliente_com_mais_de_um_agendamento": q("select count(*) from (select cliente_id from agendamentos "
                                            "group by 1 having count(*)>1)")[0][0],
    "integridade": q("pragma integrity_check")[0][0],
    "fk_violacoes": len(q("pragma foreign_key_check")),
    "horarios_agendados": sorted(x[0] for x in q("select data_hora_inicio from agendamentos")),
}
banco.close()

# ---------- 6. encerrar e limpar ----------
servidor.terminate()
try:
    servidor.wait(timeout=10)
except subprocess.TimeoutExpired:
    servidor.kill()
log.close()
fake.shutdown()
for sufixo in ("", "-wal", "-shm"):
    p = Path(str(BANCO) + sufixo)
    for _ in range(10):
        try:
            if p.exists():
                p.unlink()
            break
        except PermissionError:
            time.sleep(1)

texto_log = LOG.read_text(encoding="utf-8", errors="replace")
contagem = lambda padrao: len(re.findall(padrao, texto_log))
servidor_log = {
    "respondidas": contagem(r"\[webhook\] respondida"),
    "repetidas": contagem(r"ignorada: repetida"),
    "falha_ao_responder": contagem(r"\[webhook\] falha ao responder"),
    "falha_no_llm": contagem(r"\[ia\] falha no LLM"),
    "falha_llm_429": contagem(r"HTTP 429"),
    "respostas_barradas": contagem(r"\[ia\] resposta barrada"),
    "tracebacks": contagem(r"Traceback"),
    "database_is_locked": contagem(r"database is locked"),
    "pool_timeout": contagem(r"QueuePool limit|TimeoutError"),
}

todas_web = [m for r in resultados for m in r["web_ms"]]
todas_resp = [s for r in resultados for s in r["resp_s"]]
pct = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(len(xs) * p))] if xs else None
resumo = {
    "tutores": N,
    "dias": [d.isoformat() for d in DIAS],
    "sim_solto": args.sim_solto,
    "duracao_s": round(duracao, 1),
    "concluiram": sum(r["sucesso"] for r in resultados),
    "mensagens_enviadas_pelos_tutores": sum(r["turnos"] for r in resultados),
    "http_nao_200": [h for r in resultados for h in r["http"] if h != 200],
    "webhook_ms": {"mediana": statistics.median(todas_web) if todas_web else None,
                   "p95": pct(todas_web, 0.95), "max": max(todas_web, default=None)},
    "resposta_s": {"mediana": statistics.median(todas_resp) if todas_resp else None,
                   "p90": pct(todas_resp, 0.9), "max": max(todas_resp, default=None)},
    "instabilidade_total": sum(r["instabilidade"] for r in resultados),
    "sem_resposta_total": sum(r["sem_resposta"] for r in resultados),
    "inesperadas_total": sum(r["inesperadas"] for r in resultados),
    "sim_solto_total": sum(r["sim_solto"] for r in resultados),
    "respostas_sobrando": sobras,
    "banco": db,
    "log_do_servidor": servidor_log,
    "por_tutor": [{k: r[k] for k in ("i", "dia", "hora_pedida", "sucesso", "turnos", "agendado", "conflito",
                                     "instabilidade", "inesperadas", "sem_resposta", "sim_solto")}
                  | {"resp_max_s": max(r["resp_s"]) if r["resp_s"] else None,
                     "ultima_se_falhou": "" if r["sucesso"] else r["ultima"][:160]} for r in resultados],
}
CONVERSAS.write_text(json.dumps({str(r["i"]): r["conversa"] for r in resultados}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
RESULTADO.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(resumo, ensure_ascii=False, indent=2))
print(f"\nArquivos em: {PASTA_SAIDA}")
print("  estresse_resultado.json, estresse_conversas.json, estresse_servidor.log, diag_400.jsonl (só se houve 400)")
