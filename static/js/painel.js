/*
  Painel VetFlow - JavaScript puro, sem framework.
  - Conversa com a API do FastAPI via fetch (token JWT guardado no sessionStorage).
  - Componentes pequenos (botao, etiqueta, card...) reaproveitados em todas as abas.
  - Toda regra de negocio fica no servidor: aqui so mostramos e chamamos rotas.
  - Todo texto vindo da API passa por esc() antes de entrar no HTML.
*/

// ---------------------------------------------------------------- utilidades

const $ = (sel) => document.querySelector(sel);
const CHAVE_TOKEN = "vetflow_token";

function esc(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const reais = (centavos) => (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const hojeISO = () => new Date().toLocaleDateString("sv-SE"); // 'YYYY-MM-DD' no horario local
const dataBR = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "");
const hora = (dataHora) => dataHora.slice(11, 16);

function avisar(texto) {
  $("#aviso-texto").textContent = texto;
  $("#aviso").classList.replace("opacity-0", "opacity-100");
  clearTimeout(avisar.timer);
  avisar.timer = setTimeout(() => $("#aviso").classList.replace("opacity-100", "opacity-0"), 2800);
}

// ---------------------------------------------------------------- API

async function api(caminho, { metodo = "GET", corpo, form } = {}) {
  const cabecalhos = {};
  const token = sessionStorage.getItem(CHAVE_TOKEN);
  if (token) cabecalhos.Authorization = `Bearer ${token}`;
  let body;
  if (form) body = new URLSearchParams(form);
  else if (corpo !== undefined) {
    cabecalhos["Content-Type"] = "application/json";
    body = JSON.stringify(corpo);
  }
  const resposta = await fetch(caminho, { method: metodo, headers: cabecalhos, body });
  if (resposta.status === 401 && !form) {
    sair();
    throw new Error("Sessão expirada. Entre de novo.");
  }
  const dados = await resposta.json().catch(() => null);
  if (!resposta.ok) {
    const detalhe = Array.isArray(dados?.detail) ? "Confira os campos." : dados?.detail;
    throw new Error(detalhe || `Erro ${resposta.status}`);
  }
  return dados;
}

/** Roda uma acao da API, mostra o aviso e recarrega a aba atual. */
async function acao(caminho, corpo, mensagem) {
  try {
    await api(caminho, { metodo: "POST", corpo });
    avisar(mensagem);
    await Promise.all([carregarNumeros(), mostrarAba(estado.aba)]);
  } catch (erro) {
    avisar(erro.message);
  }
}

// ---------------------------------------------------------------- componentes

function botao(texto, { tipo = "secundario", attrs = "", tamanho = "sm" } = {}) {
  const base = "inline-flex items-center justify-center gap-1 rounded-full border-2 border-tinta font-medium transition duration-200 ease-out hover:-translate-y-0.5 disabled:opacity-40";
  const tamanhos = { sm: "px-3 py-1 text-xs", md: "px-5 py-2.5 text-sm" };
  const tipos = {
    primario: "bg-coral text-tinta shadow-solido-sm hover:shadow-none font-titulo uppercase tracking-tight",
    secundario: "bg-tinta text-white",
    contorno: "bg-white text-tinta hover:bg-gelo",
  };
  return `<button ${attrs} class="${base} ${tamanhos[tamanho]} ${tipos[tipo]}">${texto}</button>`;
}

function etiqueta(texto, estilo = "bg-white") {
  return `<span class="inline-flex items-center rounded-full border-2 border-tinta px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[1px] ${estilo}">${esc(texto)}</span>`;
}

function card(conteudo, extra = "") {
  return `<article class="rounded-xl border-2 border-tinta bg-white p-4 shadow-solido transition duration-200 ease-out hover:-translate-y-0.5 hover:shadow-solido-sm ${extra}">${conteudo}</article>`;
}

function rotulo(texto) {
  return `<p class="text-[11px] font-medium uppercase tracking-[1px] text-tinta/60">${texto}</p>`;
}

function titulo(texto, apoio = "") {
  return `<div class="mb-5 flex flex-wrap items-end justify-between gap-3">
    <h2 class="font-titulo text-3xl uppercase leading-[0.9] tracking-tight sm:text-4xl">${texto}</h2>${apoio}</div>`;
}

function vazio(texto) {
  return `<div class="rounded-xl border-2 border-dashed border-tinta/40 bg-white/60 p-8 text-center text-sm text-tinta/70">${texto}</div>`;
}

function campo(nome, rotuloTexto, { tipo = "text", valor = "", extra = "" } = {}) {
  return `<label class="block"><span class="text-[11px] font-medium uppercase tracking-[1px]">${rotuloTexto}</span>
    <input name="${nome}" type="${tipo}" value="${esc(valor)}" ${extra} class="mt-1 w-full rounded-xl border-2 border-tinta bg-white px-3 py-2 outline-none focus:ring-4 focus:ring-turquesa/50"></label>`;
}

const ESTILO_STATUS = {
  agendado: "bg-white", confirmado: "bg-turquesa", concluido: "bg-tinta text-white",
  faltou: "bg-gelo line-through", cancelado: "bg-gelo line-through",
  pendente: "bg-white", separando: "bg-gelo", pronto: "bg-turquesa", entregue: "bg-tinta text-white",
};

// Ilustracao original: cao em contorno grosso, degrade cinza, coleira coral e xicara de cafe.
// Cada desenho tem o SEU id de degrade: com id repetido o navegador usaria o da tela escondida.
let contadorIlustracao = 0;
function ilustracaoCao() {
  const pelo = `pelo-${++contadorIlustracao}`;
  return desenhoCao().replaceAll('id="pelo"', `id="${pelo}"`).replaceAll("url(#pelo)", `url(#${pelo})`);
}

function desenhoCao() {
  return `<svg viewBox="0 0 420 380" role="img" aria-label="Cachorro ilustrado tomando café" class="group w-full overflow-visible">
    <defs>
      <linearGradient id="pelo" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" style="stop-color: var(--color-pelo-claro)"/><stop offset="1" style="stop-color: var(--color-pelo-escuro)"/>
      </linearGradient>
    </defs>
    <g fill="url(#pelo)" stroke="var(--color-tinta)" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">
      <path d="M95 380 C95 300 130 255 205 250 C280 255 318 300 318 380 Z"/>
      <g class="origin-[120px_90px] group-hover:animate-orelha">
        <path d="M128 92 C88 92 62 140 74 205 C80 236 112 238 122 208 C130 182 136 140 148 112 Z"/>
      </g>
      <g class="origin-[290px_90px] group-hover:animate-orelha">
        <path d="M290 92 C330 92 356 140 344 205 C338 236 306 238 296 208 C288 182 282 140 270 112 Z"/>
      </g>
      <path d="M209 58 C150 58 116 104 118 160 C120 214 156 262 209 262 C262 262 298 214 300 160 C302 104 268 58 209 58 Z"/>
      <path d="M209 168 C176 168 156 188 158 212 C160 238 184 252 209 252 C234 252 258 238 260 212 C262 188 242 168 209 168 Z"/>
      <path d="M150 106 C162 98 176 98 186 106" fill="none" stroke-width="3"/>
      <path d="M232 106 C242 98 256 98 268 106" fill="none" stroke-width="3"/>
    </g>
    <g fill="var(--color-tinta)">
      <ellipse cx="172" cy="136" rx="10" ry="12"/><ellipse cx="246" cy="136" rx="10" ry="12"/>
      <circle cx="175" cy="132" r="3" fill="var(--color-pelo-claro)"/><circle cx="249" cy="132" r="3" fill="var(--color-pelo-claro)"/>
      <path d="M190 182 C190 172 228 172 228 182 C228 194 216 200 209 200 C202 200 190 194 190 182 Z"/>
    </g>
    <g fill="none" stroke="var(--color-tinta)" stroke-width="3" stroke-linecap="round">
      <path d="M209 200 L209 214"/><path d="M182 214 C192 226 202 222 209 214 C216 222 226 226 236 214"/>
      <path d="M150 196 L120 190 M150 206 L118 210 M268 196 L298 190 M268 206 L300 210"/>
    </g>
    <g class="origin-[209px_220px] animate-lingua">
      <path d="M196 220 C196 250 222 250 222 220 Z" fill="var(--color-coral)" stroke="var(--color-tinta)" stroke-width="4" stroke-linejoin="round"/>
      <path d="M209 224 L209 238" stroke="var(--color-tinta)" stroke-width="2.5" stroke-linecap="round"/>
    </g>
    <path d="M140 262 C170 280 248 280 278 262 L282 282 C250 302 168 302 136 282 Z" fill="var(--color-coral)" stroke="var(--color-tinta)" stroke-width="4" stroke-linejoin="round"/>
    <circle cx="209" cy="304" r="13" fill="url(#pelo)" stroke="var(--color-tinta)" stroke-width="4"/>
    <g stroke="var(--color-tinta)" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">
      <path d="M318 262 L384 262 L376 340 C374 352 330 352 328 340 Z" fill="url(#pelo)"/>
      <path d="M382 280 C410 280 410 318 378 316" fill="none"/>
      <path d="M326 276 L378 276" fill="none" stroke-width="3"/>
    </g>
    <g fill="none" stroke="var(--color-tinta)" stroke-width="3" stroke-linecap="round">
      <path class="animate-vapor" d="M340 246 C332 232 348 226 340 212"/>
      <path class="animate-vapor [animation-delay:0.8s]" d="M362 246 C354 232 370 226 362 212"/>
    </g>
  </svg>`;
}

// ---------------------------------------------------------------- estado e login

const estado = { aba: "agenda", dataAgenda: hojeISO(), filtroPedidos: "abertos", buscaClientes: "" };

function sair() {
  sessionStorage.removeItem(CHAVE_TOKEN);
  $("#tela-app").classList.add("hidden");
  $("#tela-login").classList.remove("hidden");
}

async function entrar(evento) {
  evento.preventDefault();
  const dados = new FormData(evento.target);
  const erro = $("#erro-login");
  erro.classList.add("hidden");
  try {
    const token = await api("/auth/login", { metodo: "POST", form: { username: dados.get("email"), password: dados.get("senha") } });
    sessionStorage.setItem(CHAVE_TOKEN, token.access_token);
    evento.target.reset();
    await iniciarApp();
  } catch (e) {
    erro.textContent = e.message || "Não foi possível entrar.";
    erro.classList.remove("hidden");
  }
}

async function iniciarApp() {
  let usuario;
  try {
    usuario = await api("/auth/eu");
  } catch {
    return sair();
  }
  $("#tela-login").classList.add("hidden");
  $("#tela-app").classList.remove("hidden");
  const h = new Date().getHours();
  $("#hero-saudacao").textContent = h < 12 ? "Bom dia," : h < 18 ? "Boa tarde," : "Boa noite,";
  $("#hero-nome").textContent = usuario.nome.split(" ")[0];
  $("#usuario-nome").textContent = `${usuario.nome} · ${usuario.papel}`;
  $("#hero-data").textContent = new Date().toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  desenharAbas();
  await Promise.all([carregarNumeros(), mostrarAba(estado.aba)]);
}

// ---------------------------------------------------------------- numeros do topo

async function carregarNumeros() {
  const r = await api("/relatorios/resumo");
  const itens = [
    ["Agendamentos hoje", r.agendamentos_hoje, "bg-turquesa", "agenda", "Ver agenda"],
    ["Pedidos em aberto", r.pedidos_abertos, "bg-white", "pedidos", "Ver pedidos"],
    ["Recompras vencidas", r.recorrencias_vencidas, "bg-tinta text-white shadow-solido-turquesa!", "recompras", "Ver recompras"],
    ["Vendas no mês", reais(r.vendas_mes_centavos), "bg-white", "relatorio", "Ver relatório"],
  ];
  $("#numeros").innerHTML = itens.map(([nome, valor, cor, aba, link]) => `
    <button data-ir="${aba}" class="flex min-h-36 flex-col justify-between rounded-xl border-2 border-tinta p-4 text-left shadow-solido transition duration-200 ease-out hover:-translate-y-0.5 hover:shadow-solido-sm ${cor}">
      <span class="text-[11px] font-medium uppercase tracking-[1px] opacity-80">${nome}</span>
      <span class="font-titulo text-3xl leading-none tracking-tight sm:text-4xl">${esc(valor)}</span>
      <span class="text-sm font-medium">${link} →</span>
    </button>`).join("");
  estado.estoqueBaixo = r.produtos_estoque_baixo;
  desenharAbas();
}

// ---------------------------------------------------------------- abas

const ABAS = [
  ["agenda", "Agenda"], ["pedidos", "Pedidos"], ["recompras", "Recompras"],
  ["produtos", "Produtos"], ["clientes", "Clientes"], ["relatorio", "Relatório"],
];

function desenharAbas() {
  $("#abas").innerHTML = ABAS.map(([id, nome]) => {
    const ativa = estado.aba === id;
    const alerta = id === "produtos" && estado.estoqueBaixo
      ? `<span class="ml-1 rounded-full border-2 border-tinta bg-coral px-1.5 text-[10px] leading-4">${estado.estoqueBaixo}</span>` : "";
    return `<button data-aba="${id}" class="shrink-0 rounded-full border-2 border-tinta px-4 py-2 text-sm font-medium transition duration-200 ease-out ${ativa ? "bg-tinta text-white shadow-solido-turquesa" : "bg-white hover:-translate-y-0.5"}">${nome}${alerta}</button>`;
  }).join("");
}

async function mostrarAba(aba) {
  estado.aba = aba;
  desenharAbas();
  const conteudo = $("#conteudo");
  try {
    conteudo.innerHTML = await TELAS[aba]();
  } catch (erro) {
    conteudo.innerHTML = vazio(esc(erro.message));
  }
}

// ---------------------------------------------------------------- telas

async function telaAgenda() {
  const lista = await api(`/agendamentos?data=${estado.dataAgenda}`);
  const filtro = `<label class="flex items-center gap-2 text-sm font-medium">Dia
    <input id="data-agenda" type="date" value="${estado.dataAgenda}" class="rounded-xl border-2 border-tinta bg-white px-3 py-1.5 outline-none focus:ring-4 focus:ring-turquesa/50"></label>`;
  if (!lista.length) return titulo("Agenda", filtro) + vazio("Nenhum agendamento nesse dia. 🐾");
  const cards = lista.map((a) => {
    const aberto = ["agendado", "confirmado"].includes(a.status);
    const botoes = aberto ? [
      a.status === "agendado" ? botao("Confirmar", { attrs: `data-ag-status="confirmado" data-id="${a.id}"` }) : "",
      botao("Concluir", { attrs: `data-ag-status="concluido" data-id="${a.id}"` }),
      botao("Faltou", { tipo: "contorno", attrs: `data-ag-status="faltou" data-id="${a.id}"` }),
      botao("Cancelar", { tipo: "contorno", attrs: `data-ag-cancelar="${a.id}"` }),
    ].join("") : "";
    return card(`
      <div class="flex items-start justify-between gap-3">
        <div><p class="font-titulo text-3xl leading-none tracking-tight">${hora(a.data_hora_inicio)}</p>
          ${rotulo(`até ${hora(a.data_hora_fim)}`)}</div>
        ${etiqueta(a.status, ESTILO_STATUS[a.status])}
      </div>
      <p class="mt-3 font-titulo text-lg uppercase leading-tight">${esc(a.servico_nome)}</p>
      <p class="mt-1 text-sm">${esc(a.pet_nome)} · tutor(a) ${esc(a.cliente_nome)}</p>
      <p class="text-sm text-tinta/70">${esc(a.profissional_nome)} · via ${esc(a.origem)}</p>
      ${botoes ? `<div class="mt-4 flex flex-wrap gap-2">${botoes}</div>` : ""}`,
    a.status === "cancelado" || a.status === "faltou" ? "opacity-60" : "");
  });
  return titulo("Agenda", filtro) + `<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

const PROXIMO_STATUS = { pendente: "confirmado", confirmado: "separando", separando: "pronto", pronto: "entregue" };
const NOME_STATUS = { confirmado: "Confirmar", separando: "Separar", pronto: "Marcar pronto", entregue: "Entregar" };
const ETAPAS_PEDIDO = ["pendente", "confirmado", "separando", "pronto", "entregue"];

async function telaPedidos() {
  const filtros = { abertos: "?abertos=true", todos: "", cancelado: "?status=cancelado" };
  const lista = await api(`/pedidos${filtros[estado.filtroPedidos]}`);
  const chips = [["abertos", "Em aberto"], ["todos", "Todos"], ["cancelado", "Cancelados"]].map(([id, nome]) =>
    `<button data-filtro-pedidos="${id}" class="rounded-full border-2 border-tinta px-3 py-1 text-xs font-medium ${estado.filtroPedidos === id ? "bg-turquesa" : "bg-white"}">${nome}</button>`).join("");
  const topo = titulo("Pedidos", `<div class="flex gap-2">${chips}</div>`);
  if (!lista.length) return topo + vazio("Nenhum pedido por aqui.");
  const cards = lista.map((p) => {
    const passo = ETAPAS_PEDIDO.indexOf(p.status);
    const trilha = p.status === "cancelado" ? "" : `<div class="mt-4 flex gap-1">${ETAPAS_PEDIDO.map((_, i) =>
      `<span class="h-2 flex-1 rounded-full border-2 border-tinta ${i <= passo ? "bg-turquesa" : "bg-white"}"></span>`).join("")}</div>`;
    const proximo = PROXIMO_STATUS[p.status];
    const botoes = [
      proximo ? botao(`${NOME_STATUS[proximo]} →`, { attrs: `data-ped-status="${proximo}" data-id="${p.id}"` }) : "",
      !["entregue", "cancelado"].includes(p.status) ? botao("Cancelar", { tipo: "contorno", attrs: `data-ped-cancelar="${p.id}"` }) : "",
    ].join("");
    const itens = p.itens.map((i) => `<li>${i.quantidade}x ${esc(i.produto_nome)} <span class="text-tinta/60">· ${reais(i.preco_unit_centavos)}</span></li>`).join("");
    return card(`
      <div class="flex items-start justify-between gap-3">
        <div>${rotulo(`Pedido #${p.id} · ${dataBR(p.criado_em)} ${hora(p.criado_em)}`)}
          <p class="mt-1 font-titulo text-lg uppercase leading-tight">${esc(p.cliente_nome)}</p></div>
        ${etiqueta(p.status, ESTILO_STATUS[p.status])}
      </div>
      <ul class="mt-3 space-y-0.5 text-sm">${itens}</ul>
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <span class="font-titulo text-2xl tracking-tight">${reais(p.total_centavos)}</span>
        ${etiqueta(p.entrega_tipo === "entrega" ? "Entrega" : "Retirada", "bg-gelo")}
        ${etiqueta(p.origem === "recorrencia" ? "recompra" : p.origem, "bg-white")}
      </div>
      ${p.endereco ? `<p class="mt-2 text-sm text-tinta/70">📍 ${esc(p.endereco)}</p>` : ""}
      ${trilha}
      ${botoes ? `<div class="mt-4 flex flex-wrap gap-2">${botoes}</div>` : ""}`,
    p.status === "cancelado" ? "opacity-60" : "");
  });
  return topo + `<div class="grid gap-4 md:grid-cols-2">${cards.join("")}</div>`;
}

async function telaRecompras() {
  const lista = await api("/recorrencias?so_ativas=false");
  const hoje = hojeISO();
  const explicacao = card(`
    <div class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div>${rotulo("Rotina automática · todo dia às 12h")}
        <p class="mt-1 max-w-xl text-sm">O bot manda um lembrete no WhatsApp para cada recompra vencida e só faz o pedido quando o tutor responde <b>sim</b>. Quem responde <b>parar</b> não recebe mais.</p></div>
      ${botao("Rodar recompras agora →", { tipo: "primario", tamanho: "md", attrs: "data-rodar-recompras" })}
    </div>`, "bg-gelo");
  if (!lista.length) return titulo("Recompras") + explicacao + `<div class="mt-6">${vazio("Nenhuma recompra criada ainda. Os tutores criam pelo WhatsApp.")}</div>`;
  const cards = lista.map((r) => {
    const vencida = r.ativa && r.proxima_data <= hoje;
    const situacao = !r.ativa ? etiqueta("Pausada", "bg-gelo") : vencida ? etiqueta("Vence hoje", "bg-turquesa") : etiqueta("Ativa", "bg-white");
    const botoes = r.ativa
      ? botao("Antecipar p/ hoje", { attrs: `data-rec="antecipar" data-id="${r.id}"` }) + botao("Pausar", { tipo: "contorno", attrs: `data-rec="pausar" data-id="${r.id}"` })
      : botao("Reativar", { attrs: `data-rec="reativar" data-id="${r.id}"` });
    return card(`
      <div class="flex items-start justify-between gap-3">
        <div>${rotulo(esc(r.cliente_nome) + (r.pet_nome ? ` · ${esc(r.pet_nome)}` : ""))}
          <p class="mt-1 font-titulo text-lg uppercase leading-tight">${r.quantidade}x ${esc(r.produto_nome)}</p></div>
        ${situacao}
      </div>
      <p class="mt-2 text-sm">A cada <b>${r.intervalo_dias} dias</b> · ${reais(r.preco_unit_centavos * r.quantidade)} · ${r.entrega_tipo === "entrega" ? "entrega" : "retirada"}</p>
      <p class="text-sm text-tinta/70">Próximo lembrete: ${dataBR(r.proxima_data)}</p>
      <div class="mt-4 flex flex-wrap gap-2">${botoes}</div>`, r.ativa ? "" : "opacity-60");
  });
  return titulo("Recompras") + explicacao + `<div class="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

const CATEGORIAS = { racao: "Ração", areia: "Areia", higiene: "Higiene", outro: "Outros" };

async function telaProdutos() {
  const lista = await api("/produtos?incluir_inativos=true");
  const novo = `<details class="group mb-6 rounded-xl border-2 border-tinta bg-white shadow-solido">
    <summary class="flex cursor-pointer list-none items-center justify-between p-4 font-titulo uppercase tracking-tight">Novo produto <span class="transition group-open:rotate-45">+</span></summary>
    <form id="form-produto" class="grid gap-3 border-t-2 border-tinta p-4 sm:grid-cols-2 lg:grid-cols-5">
      ${campo("nome", "Nome", { extra: "required" })}
      <label class="block"><span class="text-[11px] font-medium uppercase tracking-[1px]">Categoria</span>
        <select name="categoria" class="mt-1 w-full rounded-xl border-2 border-tinta bg-white px-3 py-2 outline-none focus:ring-4 focus:ring-turquesa/50">
          ${Object.entries(CATEGORIAS).map(([v, n]) => `<option value="${v}">${n}</option>`).join("")}</select></label>
      ${campo("unidade", "Unidade (ex.: 15 kg)")}
      ${campo("preco", "Preço (R$)", { tipo: "number", extra: 'min="0" step="0.01" required' })}
      ${campo("estoque", "Estoque", { tipo: "number", valor: "0", extra: 'min="0" step="1" required' })}
      <div class="sm:col-span-2 lg:col-span-5">${botao("Salvar produto", { tamanho: "md" })}</div>
    </form></details>`;
  if (!lista.length) return titulo("Produtos") + novo + vazio("Nenhum produto cadastrado.");
  const cards = lista.map((p) => {
    const baixo = p.ativo && p.estoque < 5;
    return card(`
      <div class="flex items-start justify-between gap-2">
        ${etiqueta(CATEGORIAS[p.categoria] || p.categoria, "bg-gelo")}
        ${!p.ativo ? etiqueta("Inativo", "bg-gelo") : baixo ? etiqueta(p.estoque ? "Estoque baixo" : "Sem estoque", "bg-turquesa") : ""}
      </div>
      <p class="mt-3 font-titulo text-lg uppercase leading-tight">${esc(p.nome)}</p>
      <p class="text-sm text-tinta/70">${esc(p.unidade || "")}</p>
      <p class="mt-2 font-titulo text-2xl tracking-tight">${reais(p.preco_centavos)}</p>
      <div class="mt-4 flex items-center justify-between gap-2">
        <div class="flex items-center overflow-hidden rounded-full border-2 border-tinta">
          <button data-estoque="-1" data-id="${p.id}" data-atual="${p.estoque}" class="px-3 py-1 font-titulo hover:bg-gelo" aria-label="Diminuir estoque">−</button>
          <span class="min-w-12 border-x-2 border-tinta bg-white px-2 py-1 text-center text-sm font-medium">${p.estoque}</span>
          <button data-estoque="1" data-id="${p.id}" data-atual="${p.estoque}" class="px-3 py-1 font-titulo hover:bg-gelo" aria-label="Aumentar estoque">+</button>
        </div>
        ${p.ativo ? botao("Desativar", { tipo: "contorno", attrs: `data-prod="desativar" data-id="${p.id}"` })
                  : botao("Reativar", { attrs: `data-prod="reativar" data-id="${p.id}"` })}
      </div>`, p.ativo ? "" : "opacity-60");
  });
  return titulo("Produtos") + novo + `<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

async function telaClientes() {
  const busca = estado.buscaClientes;
  const lista = await api(`/clientes?limite=50${busca ? `&busca=${encodeURIComponent(busca)}` : ""}`);
  const filtro = `<form id="form-busca" class="flex gap-2"><input name="busca" value="${esc(busca)}" placeholder="Nome ou telefone" class="w-48 rounded-xl border-2 border-tinta bg-white px-3 py-1.5 text-sm outline-none focus:ring-4 focus:ring-turquesa/50 sm:w-64">${botao("Buscar")}</form>`;
  if (!lista.length) return titulo("Clientes", filtro) + vazio("Nenhum cliente encontrado.");
  const linhas = lista.map((c) => `
    <li class="flex flex-wrap items-center justify-between gap-2 border-b-2 border-tinta/10 px-4 py-3 last:border-0">
      <div><p class="font-medium">${esc(c.nome)}</p><p class="text-sm text-tinta/70">${esc(c.telefone)}${c.email ? ` · ${esc(c.email)}` : ""}</p></div>
      <div class="flex flex-wrap gap-2">
        ${c.aceita_lembretes ? etiqueta("Lembretes on", "bg-turquesa") : etiqueta("Pediu parar", "bg-gelo")}
        ${c.consentimento_lgpd_em ? etiqueta(`LGPD ${dataBR(c.consentimento_lgpd_em.slice(0, 10))}`, "bg-white") : ""}
        ${c.ativo ? "" : etiqueta("Inativo", "bg-gelo")}
      </div>
    </li>`).join("");
  return titulo("Clientes", filtro) + `<ul class="rounded-xl border-2 border-tinta bg-white shadow-solido">${linhas}</ul>`;
}

async function telaRelatorio() {
  const fim = estado.fimRelatorio || hojeISO();
  const inicio = estado.inicioRelatorio || `${fim.slice(0, 8)}01`;
  const r = await api(`/relatorios/vendas?inicio=${inicio}&fim=${fim}`);
  const periodo = `<form id="form-periodo" class="flex flex-wrap items-end gap-2">
    ${campo("inicio", "De", { tipo: "date", valor: inicio })}${campo("fim", "Até", { tipo: "date", valor: fim })}${botao("Ver", { tamanho: "md" })}</form>`;
  const kpis = [["Vendido", reais(r.total_centavos), "bg-turquesa"], ["Pedidos", r.pedidos, "bg-white"],
    ["Ticket médio", reais(r.ticket_medio_centavos), "bg-tinta text-white shadow-solido-turquesa!"]]
    .map(([n, v, cor]) => `<div class="rounded-xl border-2 border-tinta p-4 shadow-solido ${cor}">
      <p class="text-[11px] font-medium uppercase tracking-[1px] opacity-80">${n}</p>
      <p class="mt-2 font-titulo text-3xl tracking-tight">${esc(v)}</p></div>`).join("");
  const maiorDia = Math.max(1, ...r.por_dia.map((d) => d.total_centavos));
  const barras = r.por_dia.length ? `<div class="flex h-48 items-end gap-2 overflow-x-auto">${r.por_dia.map((d) => `
      <div class="flex h-full min-w-10 max-w-16 flex-1 flex-col items-center justify-end gap-1" title="${reais(d.total_centavos)}">
        <span class="text-[10px] font-medium">${reais(d.total_centavos).replace(",00", "")}</span>
        <div class="w-full rounded-t-md border-2 border-tinta bg-turquesa" style="height:${Math.max(6, (d.total_centavos / maiorDia) * 100)}%"></div>
        <span class="text-[10px] font-medium uppercase">${dataBR(d.dia)}</span></div>`).join("")}</div>` : vazio("Sem vendas no período.");
  const maiorProduto = Math.max(1, ...r.por_produto.map((p) => p.total_centavos));
  const produtos = r.por_produto.length ? `<ul class="space-y-3">${r.por_produto.map((p) => `
      <li><div class="flex justify-between text-sm"><span class="font-medium">${esc(p.produto_nome)}</span><span>${p.quantidade} un · ${reais(p.total_centavos)}</span></div>
        <div class="mt-1 h-3 overflow-hidden rounded-full border-2 border-tinta bg-white"><div class="h-full bg-turquesa" style="width:${(p.total_centavos / maiorProduto) * 100}%"></div></div></li>`).join("")}</ul>`
    : vazio("Sem produtos vendidos.");
  return titulo("Relatório de vendas", periodo) + `
    <div class="grid gap-4 sm:grid-cols-3">${kpis}</div>
    <div class="mt-6 grid gap-6 lg:grid-cols-2">
      ${card(rotulo("Vendas por dia") + `<div class="mt-4">${barras}</div>`)}
      ${card(rotulo("Mais vendidos") + `<div class="mt-4">${produtos}</div>`)}
    </div>
    <p class="mt-4 text-[11px] font-medium uppercase tracking-[1px] text-tinta/60">Pedidos cancelados não entram na conta</p>`;
}

const TELAS = { agenda: telaAgenda, pedidos: telaPedidos, recompras: telaRecompras, produtos: telaProdutos, clientes: telaClientes, relatorio: telaRelatorio };

// ---------------------------------------------------------------- eventos (delegacao)

async function rodarRecompras() {
  try {
    const r = await api("/recorrencias/rodar", { metodo: "POST" });
    avisar(`Recompras: ${r.enviados} enviada(s), ${r.pulados} esperando, ${r.falhas} falha(s)`);
    await Promise.all([carregarNumeros(), mostrarAba(estado.aba)]);
  } catch (erro) {
    avisar(erro.message);
  }
}

document.addEventListener("click", async (e) => {
  const alvo = e.target.closest("button");
  if (!alvo) return;
  const d = alvo.dataset;
  if (d.aba) return mostrarAba(d.aba);
  if (d.ir) return mostrarAba(d.ir);
  if (alvo.id === "botao-sair") return sair();
  if (alvo.id === "botao-rodar-hero" || "rodarRecompras" in d) return rodarRecompras();
  if (d.agStatus) return acao(`/agendamentos/${d.id}/status`, { status: d.agStatus }, "Agendamento atualizado ✅");
  if (d.agCancelar && confirm("Cancelar este agendamento? O horário volta a ficar livre.")) {
    return acao(`/agendamentos/${d.agCancelar}/cancelar`, undefined, "Agendamento cancelado");
  }
  if (d.pedStatus) return acao(`/pedidos/${d.id}/status`, { status: d.pedStatus }, "Pedido atualizado ✅");
  if (d.pedCancelar && confirm("Cancelar este pedido? Os itens voltam para o estoque.")) {
    return acao(`/pedidos/${d.pedCancelar}/cancelar`, undefined, "Pedido cancelado · estoque devolvido");
  }
  if (d.filtroPedidos) { estado.filtroPedidos = d.filtroPedidos; return mostrarAba("pedidos"); }
  if (d.rec) return acao(`/recorrencias/${d.id}/${d.rec}`, undefined, { antecipar: "Recompra vence hoje · rode a rotina", pausar: "Recompra pausada", reativar: "Recompra reativada" }[d.rec]);
  if (d.prod) return acao(`/produtos/${d.id}/${d.prod}`, undefined, d.prod === "desativar" ? "Produto desativado" : "Produto reativado");
  if (d.estoque) {
    const novo = Number(d.atual) + Number(d.estoque);
    if (novo < 0) return;
    try {
      await api(`/produtos/${d.id}`, { metodo: "PATCH", corpo: { estoque: novo } });
      await Promise.all([carregarNumeros(), mostrarAba("produtos")]);
    } catch (erro) { avisar(erro.message); }
  }
});

document.addEventListener("change", (e) => {
  if (e.target.id === "data-agenda") { estado.dataAgenda = e.target.value || hojeISO(); mostrarAba("agenda"); }
});

document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (form.id === "form-login") return entrar(e);
  e.preventDefault();
  const dados = new FormData(form);
  if (form.id === "form-busca") { estado.buscaClientes = dados.get("busca").trim(); return mostrarAba("clientes"); }
  if (form.id === "form-periodo") {
    estado.inicioRelatorio = dados.get("inicio");
    estado.fimRelatorio = dados.get("fim");
    return mostrarAba("relatorio");
  }
  if (form.id === "form-produto") {
    try {
      await api("/produtos", { metodo: "POST", corpo: {
        nome: dados.get("nome"), categoria: dados.get("categoria"), unidade: dados.get("unidade") || null,
        preco_centavos: Math.round(Number(dados.get("preco")) * 100), estoque: Number(dados.get("estoque")),
      } });
      avisar("Produto cadastrado ✅");
      await Promise.all([carregarNumeros(), mostrarAba("produtos")]);
    } catch (erro) { avisar(erro.message); }
  }
});

// ---------------------------------------------------------------- inicio

document.querySelectorAll("[data-ilustracao]").forEach((el) => { el.innerHTML = ilustracaoCao(); });
if (sessionStorage.getItem(CHAVE_TOKEN)) iniciarApp(); else sair();
