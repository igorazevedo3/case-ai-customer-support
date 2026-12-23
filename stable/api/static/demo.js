// Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
// desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.
//
// A demo: reproduz a conversa gravada ou fala com a API, lendo o streaming SSE "na mão"
// (EventSource não aceita POST nem cabeçalhos). A chave da OpenAI fica só no campo da tela:
// nada de localStorage, cookie ou endereço.
const $ = (id) => document.getElementById(id);
const conversa = $("conversa"), mensagem = $("mensagem"), enviar = $("enviar"), chave = $("chave");
const GRAVACAO = JSON.parse($("gravacao").textContent);
const AGENTES = {
  pedido: "Atendido pelo agente de pedidos",
  politica: "Atendido pelo agente de políticas",
  reclamacao: "Atendido pelo agente de reclamações",
  saudacao: "Resposta pronta, sem agente",
  fora_escopo: "Fora do assunto da loja: resposta pronta, sem agente",
};
const lerConversa = () => localStorage.getItem("conversa");
let threadId = null;
let aguardando = false; // há uma aprovação esperando decisão
let ocupado = false;

function atualizar() {
  enviar.disabled = ocupado || aguardando;
  mensagem.disabled = aguardando;
  $("nova").hidden = !threadId || ocupado;
}

function guardar(id) {
  threadId = id;
  if (id) localStorage.setItem("conversa", id);
  else localStorage.removeItem("conversa");
  atualizar();
}

function criar(tag, classe, texto = "") {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  el.textContent = texto;
  return el;
}

function incluir(el) {
  conversa.appendChild(el);
  el.scrollIntoView({ block: "nearest" });
  return el;
}

// Só **negrito**, montado com nós de texto: o que vem do LLM nunca vira HTML.
function escrever(el, texto) {
  el.replaceChildren(
    ...texto.split(/\*\*(.+?)\*\*/g).map((parte, i) => (i % 2 ? criar("strong", "", parte) : parte)),
  );
}

function resposta(texto) {
  escrever(incluir(criar("p", "ia")), texto);
}

function limparTela() {
  conversa.replaceChildren();
  aguardando = false;
  for (const b of document.querySelectorAll("[data-exemplo]")) b.removeAttribute("aria-pressed");
  atualizar();
}

function cartao(pedido, motivo) {
  const el = criar("section", "aprovacao");
  el.setAttribute("aria-label", "Aprovação");
  el.append(criar("h2", "", "A IA quer abrir um chamado. Você aprova?"), criar("p", "", `Pedido ${pedido}`));
  if (motivo !== undefined) el.append(criar("blockquote", "", motivo));
  return el;
}

/* Conversa gravada */

function reproduzir(id) {
  const turno = GRAVACAO.turnos.find((t) => t.id === id);
  if (!turno || ocupado) return;
  guardar(null);
  limparTela();
  document.querySelector(`[data-exemplo="${id}"]`).setAttribute("aria-pressed", "true");
  incluir(criar("p", "selo", "Conversa gravada em 18/12/2026"));
  incluir(criar("p", "cliente", turno.cliente));
  incluir(criar("p", "quem", AGENTES[id]));
  incluir(criar("p", "detalhe", turno.passos));
  if (turno.resposta) resposta(turno.resposta);
  const { decisao } = turno;
  let botao;
  if (decisao) {
    const el = cartao(turno.proposta.pedido_id, turno.proposta.motivo);
    el.append(criar("p", "", "Nesta gravação, o atendente trocou o motivo por:"), criar("blockquote", "", decisao.motivo));
    botao = criar("button", "botao", "Aprovar com esse motivo");
    botao.type = "button";
    const acoes = criar("div", "acoes");
    acoes.append(botao);
    el.append(acoes);
    incluir(el);
  }
  incluir(criar("p", "detalhe", turno.metricas));
  if (botao)
    botao.onclick = () => {
      botao.disabled = true;
      incluir(criar("p", "detalhe", decisao.passos));
      resposta(decisao.resposta);
      incluir(criar("p", "detalhe", decisao.metricas));
      conversa.focus({ preventScroll: true });
    };
}

/* Ao vivo */

const PRECISA_DA_CHAVE = ["precisa_da_chave", "chave_invalida", "chave_recusada", "chave_sem_acesso", "chave_sem_credito"];

function falhou(codigo, texto) {
  const el = incluir(criar("p", "erro", texto));
  el.setAttribute("role", "alert");
  if (codigo === "nao_encontrada") guardar(null);
  if (PRECISA_DA_CHAVE.includes(codigo)) {
    $("propria").open = true;
    chave.focus();
  }
}

function passo(ev) {
  if (ev.intent) return `[${ev.node}] intenção: ${ev.intent}`;
  return ev.tool_call ? `[${ev.node}] → ${ev.tool_call}` : `[${ev.node}] ✓ ${ev.tool_result}`;
}

/** Devolve o código do erro, ou null se o turno terminou bem. */
async function transmitir(endereco, corpo) {
  ocupado = true;
  atualizar();
  const quem = incluir(criar("p", "quem", "A IA está lendo a mensagem…"));
  const passos = incluir(criar("p", "detalhe"));
  let balao = null;
  let erro = null;
  let atendido = false;
  let terminou = false;
  const tratar = (ev) => {
    if (ev.type === "inicio") guardar(ev.thread_id);
    else if (ev.type === "step") {
      if (ev.intent) {
        quem.textContent = AGENTES[ev.intent];
        atendido = true;
      }
      passos.textContent += (passos.textContent ? " · " : "") + passo(ev);
    } else if (ev.type === "token") {
      balao ??= incluir(criar("p", "ia"));
      balao.textContent += ev.text;
    } else if (ev.type === "answer") {
      balao ??= incluir(criar("p", "ia"));
      escrever(balao, ev.text);
    } else if (ev.type === "interrupt") pedirAprovacao(ev.pendente);
    else if (ev.type === "done") {
      const m = ev.metrics;
      const segundos = (m.latency_ms / 1000).toFixed(1);
      incluir(criar("p", "detalhe", `${m.input_tokens + m.output_tokens} tokens · US$ ${m.cost_usd.toFixed(5)} · ${segundos}s`));
      terminou = true;
    } else if (ev.type === "error") {
      erro = ev.codigo;
      falhou(ev.codigo, ev.mensagem);
    }
  };
  try {
    const res = await fetch(endereco, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-OpenAI-Key": chave.value.trim() },
      body: JSON.stringify(corpo),
    });
    if (!res.ok) {
      const { detail } = await res.json().catch(() => ({}));
      erro = detail?.codigo ?? "falha";
      falhou(erro, detail?.mensagem ?? "Não consegui enviar. Confira a mensagem e tente de novo.");
      return erro;
    }
    const leitor = res.body.getReader();
    const texto = new TextDecoder();
    let resto = "";
    for (;;) {
      const { value, done } = await leitor.read();
      if (done) break;
      resto += texto.decode(value, { stream: true });
      const partes = resto.split("\n\n");
      resto = partes.pop();
      for (const parte of partes) if (parte.startsWith("data: ")) tratar(JSON.parse(parte.slice(6)));
    }
    if (!terminou && !erro) throw new Error("interrompido");
  } catch {
    erro = "conexao";
    falhou(erro, "A conexão caiu antes do fim. Tente de novo.");
  } finally {
    if (erro || !atendido) quem.remove();
    ocupado = false;
    atualizar();
  }
  return erro;
}

function pedirAprovacao(pendente, editado) {
  const acao = pendente.acoes.find((a) => a.tool === "abrir_ticket") ?? pendente.acoes[0];
  const original = acao.args.motivo ?? "";
  aguardando = true;
  const el = cartao(acao.args.pedido_id);
  const rotulo = criar("label", "", "Motivo, escrito pela IA. Você pode mudar.");
  const campo = criar("textarea");
  campo.id = "motivo";
  campo.maxLength = 500;
  campo.value = editado ?? original;
  rotulo.htmlFor = campo.id;
  const aprovar = criar("button", "botao", "Aprovar");
  const rejeitar = criar("button", "simples", "Rejeitar");
  campo.oninput = () => (aprovar.textContent = campo.value.trim() === original ? "Aprovar" : "Aprovar com a mudança");
  campo.oninput();
  const decidir = async (corpo) => {
    aprovar.disabled = rejeitar.disabled = campo.disabled = true;
    aguardando = false;
    if (await transmitir(`/chat/${threadId}/decisao`, corpo)) await restaurar(threadId, el, campo.value);
  };
  aprovar.onclick = () => {
    const motivo = campo.value.trim();
    decidir(motivo && motivo !== original ? { decisao: "editar", args: { motivo } } : { decisao: "aprovar" });
  };
  rejeitar.onclick = () => decidir({ decisao: "rejeitar" });
  const acoes = criar("div", "acoes");
  acoes.append(aprovar, rejeitar);
  el.append(rotulo, campo, acoes);
  incluir(el);
  atualizar();
}

/** Ao recarregar a página, a conversa volta. Depois de um erro na decisão, só o cartão, com o motivo editado. */
async function restaurar(id, cartaoAntigo, motivo) {
  const res = await fetch(`/threads/${encodeURIComponent(id)}`).catch(() => null);
  if (!res?.ok) return cartaoAntigo || guardar(null);
  const { messages, pendente } = await res.json();
  if (!cartaoAntigo) {
    guardar(id);
    incluir(criar("p", "selo", "A sua conversa"));
    for (const m of messages) m.role === "human" ? incluir(criar("p", "cliente", m.text)) : resposta(m.text);
  }
  if (!pendente) return;
  cartaoAntigo?.remove();
  pedirAprovacao(pendente, motivo);
}

$("form").onsubmit = async (e) => {
  e.preventDefault();
  const texto = mensagem.value.trim();
  if (!texto || ocupado || aguardando) return;
  if (!threadId) {
    limparTela();
    incluir(criar("p", "selo", "A sua conversa"));
  }
  incluir(criar("p", "cliente", texto));
  mensagem.value = "";
  if (await transmitir("/chat", { message: texto, thread_id: threadId })) mensagem.value = texto;
  else if (!aguardando) mensagem.focus();
};
mensagem.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("form").requestSubmit();
  }
};
$("nova").onclick = () => {
  guardar(null);
  limparTela();
  mensagem.focus();
};
for (const b of document.querySelectorAll("[data-exemplo]")) b.onclick = () => reproduzir(b.dataset.exemplo);

const tecnico = $("tecnico");
tecnico.onchange = () => document.body.classList.toggle("modo-tecnico", tecnico.checked);

const pedido = new URLSearchParams(location.search);
tecnico.checked = pedido.has("tecnico");
tecnico.onchange();
if (pedido.has("exemplo")) reproduzir(pedido.get("exemplo"));
else if (lerConversa()) restaurar(lerConversa());
if (pedido.has("chave")) {
  $("propria").open = true;
  chave.focus();
}
atualizar();
