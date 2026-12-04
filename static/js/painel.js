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

// Ícones outline de 2px (mesmo peso do contorno do ESTILO.md). Só desenho, sem dados.
const ICONES = {
  agenda: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  pedidos: '<path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/>',
  recompras: '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
  produtos: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>',
  clientes: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  endereco: '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
  atendimento: '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/><path d="M8 12h.01M12 12h.01M16 12h.01"/>',
  relatorio: '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
};

function icone(nome, tamanho = "size-5") {
  return `<svg class="${tamanho} shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONES[nome]}</svg>`;
}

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

// Estado vazio com o gato mascote (pose = nome do arquivo em img/gato/gato-<pose>.png)
function vazioGato(pose, texto, dica = "") {
  return `<div class="flex flex-col items-center rounded-xl border-2 border-dashed border-tinta/40 bg-white/60 px-6 py-8 text-center">
    <img src="img/gato/gato-${pose}.png" alt="" class="h-28 w-auto select-none" draggable="false">
    <p class="mt-4 font-titulo text-lg uppercase leading-tight tracking-tight">${texto}</p>
    ${dica ? `<p class="mt-1 max-w-xs text-sm text-tinta/70">${dica}</p>` : ""}</div>`;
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

const estado = { aba: "agenda", dataAgenda: hojeISO(), filtroPedidos: "abertos", filtroProdutos: "todos", buscaClientes: "", buscaRecompras: "", dataRecompras: "", recompras: [], relatorioTipo: "vendas", statusRelatorio: "", servicoRelatorio: "" };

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
    <button data-ir="${aba}" class="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-0.5 rounded-xl border-2 border-tinta p-3 text-left shadow-solido transition duration-200 ease-out hover:-translate-y-0.5 hover:shadow-solido-sm sm:flex sm:min-h-36 sm:flex-col sm:items-stretch sm:justify-between sm:p-4 ${cor}">
      <span class="flex flex-row-reverse items-center justify-end gap-2 sm:flex-row sm:items-start sm:justify-between">
        <span class="min-w-0 text-[11px] font-medium uppercase tracking-[1px] opacity-80">${nome}</span>
        ${icone(aba, "size-5 sm:size-6")}
      </span>
      <span class="col-start-2 row-span-2 row-start-1 font-titulo text-3xl leading-none tracking-tight sm:text-4xl">${esc(valor)}</span>
      <span class="text-sm font-medium">${link} →</span>
    </button>`).join("");
  estado.estoqueBaixo = r.produtos_estoque_baixo;
  estado.atendimentos = r.atendimentos_aguardando;
  desenharAbas();
}

// ---------------------------------------------------------------- abas

const ABAS = [
  ["agenda", "Agenda"], ["pedidos", "Pedidos"], ["recompras", "Recompras"],
  ["produtos", "Produtos"], ["clientes", "Clientes"], ["atendimento", "Atendimento"], ["relatorio", "Relatório"],
];

// Bolinha com um numero ao lado do nome da aba (estoque baixo, conversas esperando atendente)
const ALERTAS_ABA = { produtos: () => estado.estoqueBaixo, atendimento: () => estado.atendimentos };

function desenharAbas() {
  $("#abas").innerHTML = ABAS.map(([id, nome]) => {
    const ativa = estado.aba === id;
    const qtd = ALERTAS_ABA[id]?.();
    const alerta = qtd
      ? `<span class="ml-1 rounded-full border-2 border-tinta bg-coral px-1.5 text-[10px] leading-4">${qtd}</span>` : "";
    return `<button data-aba="${id}" class="inline-flex shrink-0 items-center gap-1.5 rounded-full border-2 border-tinta px-3 py-1.5 text-[13px] font-medium sm:gap-2 sm:px-4 sm:py-2 sm:text-sm transition duration-200 ease-out ${ativa ? "bg-tinta text-white shadow-solido-turquesa" : "bg-white hover:-translate-y-0.5"}">${icone(id, "size-4")}${nome}${alerta}</button>`;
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
  const seta = (simbolo, delta, nome) => `<button data-agenda-dia="${delta}" aria-label="${nome}" class="inline-flex size-10 items-center justify-center rounded-full border-2 border-tinta bg-white text-xl leading-none transition duration-200 ease-out hover:-translate-y-0.5 hover:bg-gelo">${simbolo}</button>`;
  const filtro = `<div class="flex flex-wrap items-center gap-2">
    ${seta("‹", -1, "Dia anterior")}${botao("Hoje", { tipo: "contorno", tamanho: "md", attrs: 'data-agenda-dia="0"' })}${seta("›", 1, "Próximo dia")}
    <input id="data-agenda" type="date" aria-label="Escolher o dia" value="${estado.dataAgenda}" class="rounded-xl border-2 border-tinta bg-white px-3 py-1.5 outline-none focus:ring-4 focus:ring-turquesa/50"></div>`;
  const diaPorExtenso = new Date(`${estado.dataAgenda}T12:00:00`).toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  if (!lista.length) {
    return titulo("Agenda", filtro) + `<p class="-mt-2 mb-4 text-sm font-medium first-letter:uppercase">${diaPorExtenso}</p>`
      + vazioGato("agendas", "Dia livre por aqui", "Os horários marcados pelo WhatsApp ou pelo painel aparecem neste dia.");
  }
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
  const resumo = `${diaPorExtenso} · ${lista.length} ${lista.length === 1 ? "agendamento" : "agendamentos"}`;
  return titulo("Agenda", filtro) + `<p class="-mt-2 mb-4 text-sm font-medium first-letter:uppercase">${resumo}</p><div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

const PROXIMO_STATUS = { pendente: "confirmado", confirmado: "separando", separando: "pronto", pronto: "entregue" };
const NOME_STATUS = { confirmado: "Confirmar", separando: "Separar", pronto: "Marcar pronto", entregue: "Entregar" };
const ETAPAS_PEDIDO = ["pendente", "confirmado", "separando", "pronto", "entregue"];

async function telaPedidos() {
  const filtros = { abertos: "?abertos=true", todos: "" };
  const consulta = filtros[estado.filtroPedidos] ?? `?status=${estado.filtroPedidos}`;
  const lista = await api(`/pedidos${consulta}`);
  const opcao = (id, nome) => `<option value="${id}"${estado.filtroPedidos === id ? " selected" : ""}>${nome}</option>`;
  const filtro = `<label class="flex items-center gap-2 text-sm font-medium">Mostrar
    <select id="filtro-pedidos" class="cursor-pointer rounded-xl border-2 border-tinta bg-white px-3 py-1.5 text-sm outline-none focus:ring-4 focus:ring-turquesa/50">
      ${opcao("abertos", "Em aberto")}${opcao("todos", "Todos")}
      <optgroup label="Por status">${ETAPAS_PEDIDO.concat("cancelado").map((st) => opcao(st, st[0].toUpperCase() + st.slice(1))).join("")}</optgroup>
    </select></label>`;
  const topo = titulo("Pedidos", filtro);
  if (!lista.length) {
    const dicas = { abertos: "Quando um tutor fizer um pedido pelo WhatsApp, ele aparece aqui.", todos: "Ainda não há pedidos registrados." };
    const dica = dicas[estado.filtroPedidos] ?? `Nenhum pedido com o status "${estado.filtroPedidos}".`;
    return topo + vazioGato("pet-shop", "Nenhum pedido por aqui", dica);
  }
  const cards = lista.map((p) => {
    const passo = ETAPAS_PEDIDO.indexOf(p.status);
    const trilha = p.status === "cancelado" ? "" : `<div class="mt-4"><div class="flex gap-1">${ETAPAS_PEDIDO.map((_, i) =>
      `<span class="h-2 flex-1 rounded-full border-2 border-tinta ${i <= passo ? "bg-turquesa" : "bg-white"}"></span>`).join("")}</div>
      <p class="mt-1.5 text-[11px] font-medium uppercase tracking-[1px] text-tinta/60">${p.status} · etapa ${passo + 1} de ${ETAPAS_PEDIDO.length}</p></div>`;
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
      ${p.endereco ? `<p class="mt-2 flex items-start gap-1.5 text-sm text-tinta/70">${icone("endereco", "mt-0.5 size-4")}<span class="min-w-0 break-words">${esc(p.endereco)}</span></p>` : ""}
      ${trilha}
      ${botoes ? `<div class="mt-auto flex flex-wrap gap-2 pt-4">${botoes}</div>` : ""}`,
    p.status === "cancelado" ? "flex flex-col opacity-60" : "flex flex-col");
  });
  return topo + `<div class="grid gap-4 md:grid-cols-2">${cards.join("")}</div>`;
}

// Texto sem acento e em minusculas, para a busca achar "racao" em "Ração"
const semAcento = (t) => String(t ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const dataCompleta = (iso) => iso.split("-").reverse().join("/");

// Lista de recompras com a busca digitavel aplicada (redesenhada a cada tecla, sem recarregar a aba)
function listaRecomprasHtml() {
  const dia = estado.dataRecompras;
  const busca = semAcento(estado.buscaRecompras.trim());
  const hoje = hojeISO();
  const visiveis = estado.recompras.filter((r) => semAcento(`${r.produto_nome} ${r.cliente_nome} ${r.pet_nome || ""}`).includes(busca));
  if (!estado.recompras.length) {
    return dia
      ? vazioGato("agendas", "Nenhum lembrete nesse dia", `Nenhuma recompra ativa vai disparar em ${dataCompleta(dia)}. Só entram tutores que aceitam lembretes.`)
      : vazioGato("pet-shop", "Nenhuma recompra criada ainda", "Os tutores criam pelo WhatsApp.");
  }
  if (!visiveis.length) return vazioGato("pet-shop", "Nada encontrado", "Nenhuma recompra combina com a busca.");
  const resumo = dia
    ? `Lembretes previstos para <b>${dataCompleta(dia)}</b> · ${visiveis.length} ${visiveis.length === 1 ? "recompra" : "recompras"}`
    : `${visiveis.length} ${visiveis.length === 1 ? "recompra" : "recompras"}`;
  const cards = visiveis.map((r) => {
    const vencida = r.ativa && r.proxima_data <= hoje;
    const situacao = dia ? etiqueta(`Sai ${dataBR(dia)}`, "bg-turquesa")
      : !r.ativa ? etiqueta("Pausada", "bg-gelo") : vencida ? etiqueta("Vence hoje", "bg-turquesa") : etiqueta("Ativa", "bg-white");
    const botoes = r.ativa
      ? botao("Antecipar p/ hoje", { attrs: `data-rec="antecipar" data-id="${r.id}"` }) + botao("Pausar", { tipo: "contorno", attrs: `data-rec="pausar" data-id="${r.id}"` })
      : botao("Reativar", { attrs: `data-rec="reativar" data-id="${r.id}"` });
    return card(`
      <div class="flex items-start justify-between gap-3">
        <div class="min-w-0">${rotulo(esc(r.cliente_nome) + (r.pet_nome ? ` · ${esc(r.pet_nome)}` : ""))}
          <p class="mt-1 font-titulo text-lg uppercase leading-tight">${r.quantidade}x ${esc(r.produto_nome)}</p></div>
        <span class="shrink-0 whitespace-nowrap">${situacao}</span>
      </div>
      <p class="mt-2 text-sm">A cada <b>${r.intervalo_dias} dias</b> · ${reais(r.preco_unit_centavos * r.quantidade)} · ${r.entrega_tipo === "entrega" ? "entrega" : "retirada"}</p>
      <p class="text-sm text-tinta/70">${dia ? `Lembrete previsto: ${dataCompleta(dia)}` : `Próximo lembrete: ${dataBR(r.proxima_data)}`}</p>
      <div class="mt-auto flex flex-wrap gap-2 pt-4">${botoes}</div>`, r.ativa ? "flex flex-col" : "flex flex-col opacity-60");
  });
  return `<p class="mb-3 text-sm">${resumo}</p><div class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

async function telaRecompras() {
  const dia = estado.dataRecompras;
  // Sem data: todas as recompras. Com data: so as que a rotina das 12h vai lembrar nesse dia (regra no servidor)
  estado.recompras = dia ? await api(`/recorrencias/previsao?data=${dia}`) : await api("/recorrencias?so_ativas=false");
  const explicacao = `
    <div class="mb-4 flex flex-col gap-2 rounded-xl border-2 border-tinta bg-gelo p-3 shadow-solido-sm sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <div>${rotulo("Rotina automática · todo dia às 12h")}
        <p class="mt-0.5 max-w-xl text-[13px] leading-snug">O bot manda um lembrete no WhatsApp para cada recompra vencida e só faz o pedido quando o tutor responde <b>sim</b>. Quem responde <b>parar</b> não recebe mais.</p></div>
      ${botao("Rodar recompras agora →", { tipo: "primario", attrs: "data-rodar-recompras" })}
    </div>`;
  const campo = "w-full rounded-xl border-2 border-tinta bg-white px-3 py-2 text-sm outline-none focus:ring-4 focus:ring-turquesa/50";
  const filtros = `<div class="mb-5 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
    <label class="block sm:min-w-64 sm:flex-1"><span class="text-[11px] font-medium uppercase tracking-[1px]">Buscar</span>
      <input id="busca-recompras" type="search" value="${esc(estado.buscaRecompras)}" placeholder="Produto, tutor ou pet" autocomplete="off" class="mt-1 ${campo}"></label>
    <label class="block"><span class="text-[11px] font-medium uppercase tracking-[1px]">Lembretes do dia</span>
      <span class="mt-1 flex gap-2"><input id="data-recompras" type="date" min="${hojeISO()}" value="${dia}" class="${campo}">
      ${dia ? botao("Limpar", { tipo: "contorno", tamanho: "md", attrs: "data-recompras-limpar" }) : ""}</span></label>
  </div>`;
  return titulo("Recompras") + explicacao + filtros + `<div id="lista-recompras">${listaRecomprasHtml()}</div>`;
}

const ESTOQUE_BAIXO = 5; // igual a app/servicos/produtos.py: ativo com menos que isso = estoque baixo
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
  const emBaixa = (p) => p.ativo && p.estoque < ESTOQUE_BAIXO;
  const regras = { todos: () => true, baixo: emBaixa, inativos: (p) => !p.ativo };
  const visiveis = lista.filter(regras[estado.filtroProdutos] ?? ((p) => p.categoria === estado.filtroProdutos));
  if (estado.filtroProdutos === "baixo") visiveis.sort((a, b) => a.estoque - b.estoque); // os mais urgentes primeiro
  const opcao = (id, nome) => `<option value="${id}"${estado.filtroProdutos === id ? " selected" : ""}>${nome}</option>`;
  const filtro = `<label class="flex items-center gap-2 text-sm font-medium">Mostrar
    <select id="filtro-produtos" class="cursor-pointer rounded-xl border-2 border-tinta bg-white px-3 py-1.5 text-sm outline-none focus:ring-4 focus:ring-turquesa/50">
      ${opcao("todos", "Todos")}${opcao("baixo", `Estoque baixo (${lista.filter(emBaixa).length})`)}${opcao("inativos", "Inativos")}
      <optgroup label="Por categoria">${Object.entries(CATEGORIAS).map(([id, nome]) => opcao(id, nome)).join("")}</optgroup>
    </select></label>`;
  if (!visiveis.length) {
    const vazioFiltro = estado.filtroProdutos === "baixo"
      ? vazioGato("sucesso", "Estoque em dia", `Nenhum produto ativo com menos de ${ESTOQUE_BAIXO} unidades.`)
      : vazioGato("pet-shop", "Nenhum produto aqui", "Nenhum produto combina com esse filtro.");
    return titulo("Produtos", filtro) + novo + vazioFiltro;
  }
  const cards = visiveis.map((p) => {
    const baixo = emBaixa(p);
    return card(`
      <div class="flex items-start justify-between gap-2">
        ${etiqueta(CATEGORIAS[p.categoria] || p.categoria, "bg-gelo")}
        ${!p.ativo ? etiqueta("Inativo", "bg-gelo") : baixo ? etiqueta(p.estoque ? "Estoque baixo" : "Sem estoque", "bg-turquesa") : ""}
      </div>
      <p class="mt-3 font-titulo text-lg uppercase leading-tight">${esc(p.nome)}</p>
      <p class="text-sm text-tinta/70">${esc(p.unidade || "")}</p>
      <p class="mt-2 font-titulo text-2xl tracking-tight">${reais(p.preco_centavos)}</p>
      <div class="mt-auto flex items-center justify-between gap-2 pt-4">
        <div class="flex items-center overflow-hidden rounded-full border-2 border-tinta">
          <button data-estoque="-1" data-id="${p.id}" data-atual="${p.estoque}" class="px-3 py-1 font-titulo hover:bg-gelo" aria-label="Diminuir estoque">−</button>
          <span class="min-w-12 border-x-2 border-tinta bg-white px-2 py-1 text-center text-sm font-medium">${p.estoque}</span>
          <button data-estoque="1" data-id="${p.id}" data-atual="${p.estoque}" class="px-3 py-1 font-titulo hover:bg-gelo" aria-label="Aumentar estoque">+</button>
        </div>
        ${p.ativo ? botao("Desativar", { tipo: "contorno", attrs: `data-prod="desativar" data-id="${p.id}"` })
                  : botao("Reativar", { attrs: `data-prod="reativar" data-id="${p.id}"` })}
      </div>`, p.ativo ? "flex flex-col" : "flex flex-col opacity-60");
  });
  return titulo("Produtos", filtro) + novo + `<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

async function telaClientes() {
  const busca = estado.buscaClientes;
  const lista = await api(`/clientes?limite=50${busca ? `&busca=${encodeURIComponent(busca)}` : ""}`);
  const filtro = `<form id="form-busca" class="flex gap-2"><input name="busca" value="${esc(busca)}" placeholder="Nome ou telefone" class="w-48 rounded-xl border-2 border-tinta bg-white px-3 py-1.5 text-sm outline-none focus:ring-4 focus:ring-turquesa/50 sm:w-64">${botao("Buscar")}</form>`;
  if (!lista.length) return titulo("Clientes", filtro) + vazio("Nenhum cliente encontrado.");
  // Check discreto ao lado do nome: o balão (hover no desktop, toque/foco no celular) diz o dia do aceite
  const seloLgpd = (c) => {
    if (!c.consentimento_lgpd_em) return "";
    const texto = `Termo de LGPD aceito em ${c.consentimento_lgpd_em.slice(0, 10).split("-").reverse().join("/")}`;
    return `<span class="group/lgpd inline-flex cursor-default text-petroleo" tabindex="0" role="img" aria-label="${texto}">
      <svg class="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/></svg>
      <span class="pointer-events-none absolute left-4 top-0 z-10 w-max max-w-[calc(100%-2rem)] -translate-y-1/2 rounded-lg border-2 border-tinta bg-tinta px-2.5 py-1 text-xs font-medium text-white opacity-0 transition duration-150 ease-out group-hover/lgpd:opacity-100 group-focus/lgpd:opacity-100">${texto}</span></span>`;
  };
  const linhas = lista.map((c) => `
    <li class="relative flex flex-col gap-2 border-b-2 border-tinta/10 px-4 py-3 last:border-0 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <div class="min-w-0">
        <p class="flex items-center gap-1.5 font-medium"><span class="min-w-0 break-words">${esc(c.nome)}</span>${seloLgpd(c)}</p>
        <p class="break-words text-sm text-tinta/70">${esc(c.telefone)}${c.email ? ` · ${esc(c.email)}` : ""}</p>
      </div>
      <div class="flex shrink-0 flex-wrap gap-2">
        ${c.aceita_lembretes ? etiqueta("Lembretes on", "bg-turquesa") : etiqueta("Pediu parar", "bg-gelo")}
        ${c.ativo ? "" : etiqueta("Inativo", "bg-gelo")}
      </div>
    </li>`).join("");
  return titulo("Clientes", filtro) + `<ul class="rounded-xl border-2 border-tinta bg-white shadow-solido">${linhas}</ul>`;
}

// "AAAA-MM-DD HH:MM" -> "14:30" (hoje) ou "15/11 às 14:30"
const quando = (dataHora) => (dataHora.slice(0, 10) === hojeISO() ? "" : `${dataBR(dataHora.slice(0, 10))} às `) + hora(dataHora);

async function telaAtendimento() {
  const lista = await api("/atendimentos");
  const explicacao = `
    <div class="mb-5 rounded-xl border-2 border-tinta bg-gelo p-3 shadow-solido-sm">
      ${rotulo("Transbordo · Falar com um atendente")}
      <p class="mt-0.5 max-w-2xl text-[13px] leading-snug">Quando o tutor escreve <b>atendente</b> (ou escolhe a opção 11 do menu), o bot avisa e fica quieto. Responda pelo WhatsApp da clínica e, ao terminar, clique em <b>Devolver ao bot</b>. Se ninguém devolver, o bot volta sozinho depois de 24 horas.</p>
    </div>`;
  if (!lista.length) {
    return titulo("Atendimento") + explicacao
      + vazioGato("sucesso", "Ninguém esperando", "Quando um tutor pedir para falar com uma pessoa, a conversa aparece aqui.");
  }
  const cards = lista.map((a) => card(`
    <div class="flex items-start justify-between gap-3">
      <div class="min-w-0">${rotulo(`Pediu ${quando(a.desde)}`)}
        <p class="mt-1 break-words font-titulo text-lg uppercase leading-tight">${esc(a.cliente_nome || "Sem cadastro")}</p></div>
      ${etiqueta("Aguardando", "bg-turquesa")}
    </div>
    <p class="mt-2 break-words text-sm">${esc(a.telefone)}</p>
    <p class="text-sm text-tinta/70">Bot volta sozinho ${quando(a.volta_ao_bot_em)}</p>
    <div class="mt-auto flex flex-wrap gap-2 pt-4">
      ${botao("Devolver ao bot", { attrs: `data-devolver="${a.conversa_id}"` })}
      <a href="https://wa.me/${encodeURIComponent(a.telefone)}" target="_blank" rel="noopener" class="inline-flex items-center justify-center gap-1 rounded-full border-2 border-tinta bg-white px-3 py-1 text-xs font-medium text-tinta transition duration-200 ease-out hover:-translate-y-0.5 hover:bg-gelo">Abrir no WhatsApp →</a>
    </div>`, "flex flex-col"));
  const resumo = `${lista.length} ${lista.length === 1 ? "conversa esperando" : "conversas esperando"} · a mais antiga primeiro`;
  return titulo("Atendimento") + explicacao + `<p class="mb-3 text-sm">${resumo}</p><div class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">${cards.join("")}</div>`;
}

const ATALHOS_PERIODO = [["hoje", "Hoje"], ["7dias", "7 dias"], ["mes", "Este mês"], ["mespassado", "Mês passado"]];

// [inicio, fim] (AAAA-MM-DD) de cada atalho; so monta datas, a conta de vendas e do servidor
function periodoRapido(atalho) {
  const hoje = hojeISO();
  const h = new Date(`${hoje}T12:00:00`);
  if (atalho === "hoje") return [hoje, hoje];
  if (atalho === "7dias") return [new Date(h.getFullYear(), h.getMonth(), h.getDate() - 6, 12).toLocaleDateString("sv-SE"), hoje];
  if (atalho === "mes") return [`${hoje.slice(0, 8)}01`, hoje];
  return [new Date(h.getFullYear(), h.getMonth() - 1, 1, 12).toLocaleDateString("sv-SE"),
          new Date(h.getFullYear(), h.getMonth(), 0, 12).toLocaleDateString("sv-SE")];   // mes passado
}

const STATUS_AGENDAMENTO = [["agendado", "Agendado"], ["confirmado", "Confirmado"], ["concluido", "Concluído"], ["cancelado", "Cancelado"], ["faltou", "Faltou"]];

function seletor(nome, rotuloTexto, opcoes, atual) {
  const lista = opcoes.map(([valor, texto]) => `<option value="${esc(valor)}"${String(valor) === String(atual) ? " selected" : ""}>${esc(texto)}</option>`).join("");
  return `<label class="block min-w-0"><span class="text-[11px] font-medium uppercase tracking-[1px]">${rotuloTexto}</span>
    <select name="${nome}" class="mt-1 w-full min-w-0 cursor-pointer rounded-xl border-2 border-tinta bg-white px-3 py-2 outline-none focus:ring-4 focus:ring-turquesa/50">${lista}</select></label>`;
}

// Parte de cima do Relatorio (vendas e agendamentos): troca de relatorio, atalhos de periodo e formulario
function cabecalhoRelatorio(inicio, fim, filtrosExtras = "") {
  const tipos = [["vendas", "Vendas"], ["agendamentos", "Agendamentos"]].map(([id, nome]) =>
    `<button data-relatorio="${id}" class="rounded-full border-2 border-tinta px-4 py-1.5 text-[13px] font-medium transition duration-200 ease-out ${estado.relatorioTipo === id ? "bg-tinta text-white shadow-solido-turquesa" : "bg-white hover:-translate-y-0.5"}">${nome}</button>`).join("");
  const atalhos = ATALHOS_PERIODO.map(([id, nome]) => {
    const [i, f] = periodoRapido(id);
    const ativo = i === inicio && f === fim;
    return `<button data-periodo="${id}" class="rounded-full border-2 border-tinta px-3.5 py-1.5 text-[13px] font-medium transition duration-200 ease-out hover:-translate-y-0.5 ${ativo ? "bg-turquesa" : "bg-white"}">${nome}</button>`;
  }).join("");
  return `<div class="mb-5 space-y-3">
    <div class="flex flex-wrap gap-2">${tipos}</div>
    <div class="flex flex-wrap gap-2">${atalhos}</div>
    <form id="form-periodo" class="flex flex-col gap-3 sm:flex-row sm:items-end">
      <div class="grid grid-cols-2 gap-2">${campo("inicio", "De", { tipo: "date", valor: inicio })}${campo("fim", "Até", { tipo: "date", valor: fim })}</div>
      ${filtrosExtras}
      ${botao("Ver", { tamanho: "md" })}</form></div>`;
}

async function telaRelatorio() {
  const fim = estado.fimRelatorio || hojeISO();
  const inicio = estado.inicioRelatorio || `${fim.slice(0, 8)}01`;
  return estado.relatorioTipo === "agendamentos" ? relatorioAgendamentosHtml(inicio, fim) : relatorioVendasHtml(inicio, fim);
}

async function relatorioVendasHtml(inicio, fim) {
  const r = await api(`/relatorios/vendas?inicio=${inicio}&fim=${fim}`);
  const periodo = cabecalhoRelatorio(inicio, fim);
  const kpis = [["Vendido", reais(r.total_centavos), "bg-turquesa"], ["Pedidos", r.pedidos, "bg-white"],
    ["Ticket médio", reais(r.ticket_medio_centavos), "bg-tinta text-white shadow-solido-turquesa!"]]
    .map(([n, v, cor]) => `<div class="flex items-center justify-between gap-3 rounded-xl border-2 border-tinta p-3 shadow-solido sm:block sm:p-4 ${cor}">
      <p class="text-[11px] font-medium uppercase tracking-[1px] opacity-80">${n}</p>
      <p class="font-titulo text-2xl tracking-tight sm:mt-2 sm:text-3xl">${esc(v)}</p></div>`).join("");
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
  const semVendas = !r.por_dia.length && !r.por_produto.length;
  return titulo("Relatório de vendas") + periodo + `
    <div class="grid gap-3 sm:grid-cols-3 sm:gap-4">${kpis}</div>
    ${semVendas ? `<div class="mt-6">${vazioGato("pet-shop", "Sem vendas nesse período", "Escolha outro período para ver as vendas.")}</div>` : `<div class="mt-6 grid gap-6 lg:grid-cols-2">
      ${card(rotulo("Vendas por dia") + `<div class="mt-4">${barras}</div>`)}
      ${card(rotulo("Mais vendidos") + `<div class="mt-4">${produtos}</div>`)}
    </div>`}
    <p class="mt-4 text-[11px] font-medium uppercase tracking-[1px] text-tinta/60">Pedidos cancelados não entram na conta</p>`;
}

async function relatorioAgendamentosHtml(inicio, fim) {
  const consulta = `inicio=${inicio}&fim=${fim}` + (estado.statusRelatorio ? `&status=${estado.statusRelatorio}` : "")
    + (estado.servicoRelatorio ? `&servico_id=${estado.servicoRelatorio}` : "");
  const [r, servicos] = await Promise.all([api(`/relatorios/agendamentos?${consulta}`), api("/servicos?incluir_inativos=true")]);
  const filtros = `<div class="grid grid-cols-2 gap-2 sm:flex">
    ${seletor("status", "Status", [["", "Todos"], ...STATUS_AGENDAMENTO], estado.statusRelatorio)}
    ${seletor("servico_id", "Serviço", [["", "Todos"], ...servicos.map((sv) => [sv.id, sv.nome])], estado.servicoRelatorio)}</div>`;
  const cabecalho = titulo("Relatório de agendamentos") + cabecalhoRelatorio(inicio, fim, filtros);
  if (!r.total) {
    return cabecalho + vazioGato("agendas", "Nenhum agendamento nesse filtro", "Mude o período, o status ou o serviço para ver outros agendamentos.");
  }
  const qtd = (st) => r.por_status.find((x) => x.status === st).quantidade;
  const kpis = [["Total", r.total, "bg-turquesa"], ["Concluídos", qtd("concluido"), "bg-white"],
    ["Cancelados", qtd("cancelado"), "bg-white"], ["Faltaram", qtd("faltou"), "bg-tinta text-white shadow-solido-turquesa!"]]
    .map(([n, v, cor]) => `<div class="rounded-xl border-2 border-tinta p-3 shadow-solido sm:p-4 ${cor}">
      <p class="text-[11px] font-medium uppercase tracking-[1px] opacity-80">${n}</p>
      <p class="mt-1 font-titulo text-2xl tracking-tight sm:mt-2 sm:text-3xl">${v}</p></div>`).join("");

  // Cores de cada status (rosca e legenda); o laranja marca o que merece atencao
  const CORES = { agendado: ["stroke-turquesa", "bg-turquesa"], confirmado: ["stroke-petroleo", "bg-petroleo"],
    concluido: ["stroke-tinta", "bg-tinta"], cancelado: ["stroke-coral", "bg-coral"], faltou: ["stroke-pelo-escuro", "bg-pelo-escuro"] };
  const rotuloStatus = Object.fromEntries(STATUS_AGENDAMENTO);
  let acumulado = 0;
  const fatias = r.por_status.filter((x) => x.quantidade).map((x) => {
    const parte = (x.quantidade / r.total) * 100;
    const fatia = `<circle cx="18" cy="18" r="15.9155" fill="none" stroke-width="6" class="${CORES[x.status][0]}" stroke-dasharray="${parte} ${100 - parte}" stroke-dashoffset="${25 - acumulado}"/>`;
    acumulado += parte;
    return fatia;
  }).join("");
  const rosca = `<svg viewBox="-3 -3 42 42" class="size-32 shrink-0 overflow-visible sm:size-36" role="img" aria-label="Agendamentos por status">
      ${fatias}<circle cx="18" cy="18" r="19" fill="none" class="stroke-tinta" stroke-width=".6"/><circle cx="18" cy="18" r="12.9" fill="none" class="stroke-tinta" stroke-width=".6"/>
      <text x="18" y="19.5" text-anchor="middle" class="fill-tinta font-titulo" style="font-size:7px">${r.total}</text>
      <text x="18" y="23.5" text-anchor="middle" class="fill-tinta/60" style="font-size:2.4px;letter-spacing:.2px">TOTAL</text></svg>`;
  const legenda = r.por_status.map((x) => `<li class="flex items-center justify-between gap-3 text-sm ${x.quantidade ? "" : "opacity-40"}">
      <span class="flex items-center gap-2"><span class="size-3 rounded-full border-2 border-tinta ${CORES[x.status][1]}"></span>${rotuloStatus[x.status]}</span>
      <span class="font-medium">${x.quantidade}</span></li>`).join("");
  const porStatus = `<div class="flex flex-col items-center gap-4 sm:flex-row sm:justify-center sm:gap-8">${rosca}<ul class="w-full max-w-56 space-y-2">${legenda}</ul></div>`;

  // Colunas (dia, dia da semana, horario): a maior fica em laranja
  const colunas = (itens, largura = "min-w-10 max-w-16") => {
    const maior = Math.max(1, ...itens.map((x) => x.valor));
    const lider = itens.findIndex((x) => x.valor === maior);
    return `<div class="flex h-44 items-end gap-2 overflow-x-auto pb-1">${itens.map((x, n) => `
      <div class="flex h-full ${largura} flex-1 flex-col items-center justify-end gap-1" title="${esc(x.dica || x.rotulo)}: ${x.valor}">
        <span class="text-[10px] font-medium">${x.valor || ""}</span>
        <div class="w-full rounded-t-md border-2 border-tinta ${n === lider ? "bg-coral" : "bg-turquesa"}" style="height:${x.valor ? Math.max(6, (x.valor / maior) * 100) : 2}%"></div>
        <span class="text-[10px] font-medium uppercase">${x.rotulo}</span></div>`).join("")}</div>`;
  };
  const porDia = colunas(r.por_dia.map((d) => ({ rotulo: dataBR(d.dia), valor: d.quantidade })));
  const SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
  const porSemana = colunas(r.por_dia_semana.map((d) => ({ rotulo: SEMANA[d.dia_semana], valor: d.quantidade })), "min-w-8 max-w-14");
  const porHora = colunas(r.por_hora.map((h) => ({ rotulo: `${h.hora}h`, valor: h.quantidade })), "min-w-9 max-w-14");

  // Servicos: so os 6 mais agendados em barras; o resto entra em "Outros" (nao fica uma lista enorme)
  const TOPO = 6;
  const principais = r.por_servico.slice(0, TOPO).map((x) => ({ nome: x.servico_nome, valor: x.quantidade }));
  const resto = r.por_servico.slice(TOPO);
  if (resto.length) principais.push({ nome: `Outros (${resto.length} serviços)`, valor: resto.reduce((soma, x) => soma + x.quantidade, 0), outros: true });
  const maiorServico = Math.max(1, ...principais.map((x) => x.valor));
  const porServico = `<ul class="space-y-3">${principais.map((x, n) => `
      <li><div class="flex justify-between gap-3 text-sm"><span class="min-w-0 break-words font-medium">${esc(x.nome)}</span><span class="shrink-0">${x.valor}</span></div>
        <div class="mt-1 h-3 overflow-hidden rounded-full border-2 border-tinta bg-white"><div class="h-full ${x.outros ? "bg-pelo-escuro" : n === 0 ? "bg-coral" : "bg-turquesa"}" style="width:${(x.valor / maiorServico) * 100}%"></div></div></li>`).join("")}</ul>`;

  return cabecalho + `
    <div class="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">${kpis}</div>
    <div class="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
      ${card(rotulo("Agendamentos por dia") + `<div class="mt-4">${porDia}</div>`, "min-w-0")}
      ${card(rotulo("Por status") + `<div class="mt-4">${porStatus}</div>`, "min-w-0")}
      ${card(rotulo("Serviços mais agendados") + `<div class="mt-4">${porServico}</div>`, "min-w-0")}
      ${card(rotulo("Dia da semana") + `<div class="mt-4">${porSemana}</div>`, "min-w-0")}
      ${card(rotulo("Horário de pico") + `<div class="mt-4">${porHora}</div>`, "min-w-0 lg:col-span-2")}
    </div>
    <p class="mt-4 text-[11px] font-medium uppercase tracking-[1px] text-tinta/60">Conta pelo dia do horário marcado · barra laranja = o maior</p>`;
}

const TELAS = { agenda: telaAgenda, pedidos: telaPedidos, recompras: telaRecompras, produtos: telaProdutos, clientes: telaClientes, atendimento: telaAtendimento, relatorio: telaRelatorio };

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

// Anda de um dia (delta = -1 ou 1) ou volta para hoje (delta = 0)
function mudarDiaAgenda(delta) {
  const [ano, mes, dia] = estado.dataAgenda.split("-").map(Number);
  estado.dataAgenda = delta === 0 ? hojeISO() : new Date(ano, mes - 1, dia + delta).toLocaleDateString("sv-SE");
  return mostrarAba("agenda");
}

document.addEventListener("click", async (e) => {
  const alvo = e.target.closest("button");
  if (!alvo) return;
  const d = alvo.dataset;
  if (d.aba) return mostrarAba(d.aba);
  if (d.ir) return mostrarAba(d.ir);
  if ("recomprasLimpar" in d) { estado.dataRecompras = ""; return mostrarAba("recompras"); }
  if (d.relatorio) { estado.relatorioTipo = d.relatorio; return mostrarAba("relatorio"); }
  if (d.periodo) { [estado.inicioRelatorio, estado.fimRelatorio] = periodoRapido(d.periodo); return mostrarAba("relatorio"); }
  if (d.agendaDia !== undefined) return mudarDiaAgenda(Number(d.agendaDia));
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
  if (d.rec) return acao(`/recorrencias/${d.id}/${d.rec}`, undefined, { antecipar: "Recompra vence hoje · rode a rotina", pausar: "Recompra pausada", reativar: "Recompra reativada" }[d.rec]);
  if (d.devolver && confirm("Devolver esta conversa ao bot? Ele volta a responder o tutor.")) {
    return acao(`/atendimentos/${d.devolver}/devolver`, undefined, "Conversa devolvida ao bot 🤖");
  }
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

// Busca digitavel das recompras: redesenha so a lista (o campo de texto nao perde o foco)
document.addEventListener("input", (e) => {
  if (e.target.id !== "busca-recompras") return;
  estado.buscaRecompras = e.target.value;
  $("#lista-recompras").innerHTML = listaRecomprasHtml();
});

// Le o formulario do Relatorio (datas e, nos agendamentos, status e servico) para o estado e redesenha
function aplicarFormRelatorio(form) {
  const dados = new FormData(form);
  estado.inicioRelatorio = dados.get("inicio");
  estado.fimRelatorio = dados.get("fim");
  if (dados.has("status")) { estado.statusRelatorio = dados.get("status"); estado.servicoRelatorio = dados.get("servico_id"); }
  return mostrarAba("relatorio");
}

document.addEventListener("change", (e) => {
  if (e.target.closest("#form-periodo") && e.target.tagName === "SELECT") return aplicarFormRelatorio(e.target.form);
  if (e.target.id === "data-recompras") { estado.dataRecompras = e.target.value; mostrarAba("recompras"); }
  if (e.target.id === "filtro-produtos") { estado.filtroProdutos = e.target.value; mostrarAba("produtos"); }
  if (e.target.id === "filtro-pedidos") { estado.filtroPedidos = e.target.value; mostrarAba("pedidos"); }
  if (e.target.id === "data-agenda") { estado.dataAgenda = e.target.value || hojeISO(); mostrarAba("agenda"); }
});

document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (form.id === "form-login") return entrar(e);
  e.preventDefault();
  const dados = new FormData(form);
  if (form.id === "form-busca") { estado.buscaClientes = dados.get("busca").trim(); return mostrarAba("clientes"); }
  if (form.id === "form-periodo") return aplicarFormRelatorio(form);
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
