# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""API HTTP do agente (FastAPI) e as páginas do case.

Rodar:  uv run uvicorn stable.api.main:app --reload
Docs interativas (Swagger): http://127.0.0.1:8000/docs

Páginas:
  GET  /pt e /en                     apresentação do case (/ escolhe pelo idioma do navegador)
  GET  /demo                         conversa gravada e chat ao vivo

Endpoints:
  POST /chat                         envia mensagem (resposta em streaming SSE)
  POST /chat/{thread_id}/decisao     aprova/edita/rejeita ação pendente (SSE)
  GET  /threads/{thread_id}          histórico + ação pendente
  GET  /tickets                      tickets de quem pergunta
  GET  /health                       liveness (sem autenticação)

QUEM PAGA E QUEM VÊ. Há dois jeitos de entrar:
  X-OpenAI-Key   visitante: paga com a própria chave e só vê o que é da visita dele (cookie).
  X-API-Key      serviço: usa a OPENAI_API_KEY do servidor. Só existe se STABLE_API_KEY for definida.
O dono entra no identificador da conversa, então o de um não abre a do outro.

STREAMING (SSE): em vez de esperar a resposta inteira, mandamos eventos à
medida que o grafo anda — passos, tokens do texto, pedido de aprovação e,
no fim, métricas de custo/latência. A pessoa vê o agente "pensando".
"""

import json
import logging
import secrets
import traceback
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager, nullcontext
from contextvars import copy_context
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated, Literal, NoReturn

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessageChunk, HumanMessage
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import BaseModel, Field, StringConstraints

from stable import config
from stable.api import paginas
from stable.graph import SPECIALISTS
from stable.guardrails import mask_pii
from stable.identidade import gravar_cookie, hash_do_ip, ler_visitante, novo_visitante
from stable.observability import track_turn
from stable.runtime import open_runtime
from stable.store import SERVICO, LimiteAtingido
from stable.visitante import FORMATO, FalhaDaOpenAI

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("stable.api")
STATIC = Path(__file__).parent / "static"

ERROS = {
    "api_key_invalida": (401, "API key inválida (header X-API-Key)"),
    "precisa_da_chave": (401, "Para conversar ao vivo, informe a sua chave da OpenAI."),
    "sem_visita": (401, "Nenhuma conversa nesta visita."),
    "chave_invalida": (422, "Isso não parece uma chave da OpenAI. Ela começa com sk- e não tem espaços."),
    "chave_recusada": (401, "A OpenAI recusou a chave. Confira se ela foi copiada inteira e se ainda vale."),
    "chave_sem_acesso": (403, "Essa chave não tem permissão para usar os modelos desta demo."),
    "chave_sem_credito": (402, "A OpenAI não aceitou a chamada. A conta pode estar sem crédito, ou a chave chegou ao limite de gasto ou de uso."),
    "openai_fora": (502, "A OpenAI não respondeu. Tente de novo em instantes."),
    "ao_vivo_indisponivel": (503, "A conversa ao vivo não está disponível agora. Veja a conversa gravada."),
    "nao_encontrada": (404, "Conversa não encontrada. Ela pode ter expirado. Comece uma nova."),
    "aguarda_decisao": (409, "Há uma ação aguardando aprovação nesta conversa. Decida antes de continuar."),
    "sem_pendencia": (409, "Nenhuma ação pendente nesta conversa."),
    "conversa_longa": (429, "Esta conversa chegou ao limite de mensagens. Comece uma nova."),
    "muitas_conversas": (429, "O limite de conversas da demo foi atingido. Tente de novo em até 24 horas ou rode o projeto na sua máquina."),
    "falha": (500, "Algo falhou do nosso lado. Tente de novo."),
}


def _erro(codigo: str) -> dict:
    return {"codigo": codigo, "mensagem": ERROS[codigo][1]}


def _recusar(codigo: str) -> NoReturn:
    raise HTTPException(ERROS[codigo][0], _erro(codigo))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Abre o runtime (banco e grafo) no start e fecha no shutdown."""
    if problema := config.problema_para_publicar():
        logger.warning("uso ao vivo desligado: %s", problema)
    with open_runtime() as runtime:
        app.state.runtime = runtime
        yield


app = FastAPI(title="Lojinha Pixel — Agente de Suporte", version="1.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(Exception)
async def inesperado(request: Request, exc: Exception) -> JSONResponse:
    """Banco fora do ar ou configuração errada: o motivo fica no log, não na resposta."""
    return JSONResponse({"detail": _erro("falha")}, status_code=500)


@dataclass(frozen=True)
class Acesso:
    dono: str
    chave: str | None = None  # só a do visitante

    def interno(self, thread_id: str) -> str:
        """Identificador no banco. O dono faz parte dele: não há como pedir a conversa de outro."""
        return f"{self.dono}:{thread_id}"


def _servico(x_api_key: str) -> Acesso:
    # compare_digest: comparação em tempo constante (evita timing attack).
    if not config.API_KEY or not secrets.compare_digest(x_api_key.encode(), config.API_KEY.encode()):
        _recusar("api_key_invalida")
    return Acesso(SERVICO)


def quem_conversa(
    request: Request, x_api_key: str = Header(default=""), x_openai_key: str = Header(default="")
) -> Acesso:
    """A chave vem no cabeçalho, e não no corpo: um erro de validação devolveria o corpo na resposta."""
    if x_api_key:
        return _servico(x_api_key)
    chave = x_openai_key.strip()
    if not chave:
        _recusar("precisa_da_chave")
    if config.problema_para_publicar():
        _recusar("ao_vivo_indisponivel")
    if not FORMATO.fullmatch(chave):
        _recusar("chave_invalida")
    return Acesso(ler_visitante(request) or novo_visitante(), chave)


def quem_le(request: Request, x_api_key: str = Header(default="")) -> Acesso:
    if x_api_key:
        return _servico(x_api_key)
    visitante = ler_visitante(request)
    if visitante is None or config.problema_para_publicar():
        _recusar("sem_visita")
    return Acesso(visitante)


ThreadId = Annotated[str, StringConstraints(pattern=r"^[\w.-]{1,100}$")]


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: ThreadId | None = None


class DecisaoIn(BaseModel):
    decisao: Literal["aprovar", "editar", "rejeitar"]
    args: dict[str, Annotated[str, StringConstraints(max_length=500)]] = Field(default_factory=dict)
    motivo: str = Field(default="", max_length=500)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


def _registrar_falha(exc: Exception) -> str:
    """Registra o tipo e o lugar do erro, nunca a mensagem: ela pode citar a chave ou a conversa."""
    if isinstance(exc, FalhaDaOpenAI):
        logger.warning("falha no turno: %s", exc.codigo)
        return exc.codigo
    onde = traceback.extract_tb(exc.__traceback__)[-1]
    logger.error("falha no turno: %s em %s:%s", type(exc).__name__, Path(onde.filename).name, onde.lineno)
    return "falha"


def _em_um_contexto(gerador: Iterator[str]) -> Iterator[str]:
    """Roda o gerador inteiro no mesmo contexto.

    O servidor pede cada evento em um contexto novo. Sem isto, o `tracing_context` valeria só até
    o primeiro evento, e a conversa do visitante iria para o LangSmith de quem hospeda.
    """
    contexto = copy_context()
    fim = object()
    try:
        while (evento := contexto.run(next, gerador, fim)) is not fim:
            yield evento
    finally:
        contexto.run(gerador.close)


def _run_stream(graph, payload, acesso: Acesso, thread_id: str) -> Iterator[str]:
    """Roda o grafo e traduz o que acontece em eventos SSE."""
    # O LangSmith é de quem hospeda. Quem usa a própria chave não deixa rastro nele.
    rastro = tracing_context(enabled=False) if acesso.chave else nullcontext()
    with rastro, track_turn(thread_id) as (callback, metrics):
        cfg = {
            "configurable": {"thread_id": acesso.interno(thread_id)},
            "callbacks": [callback],
            # Metadados e tags aparecem no LangSmith: filtre traces por conversa.
            "metadata": {"thread_id": thread_id, "app": "stable"},
            "tags": ["stable"],
        }
        yield _sse({"type": "inicio", "thread_id": thread_id})
        try:
            for _ns, mode, chunk in graph.stream(
                payload, cfg, stream_mode=["updates", "messages"], subgraphs=True
            ):
                if mode == "messages":
                    msg, meta = chunk
                    # Só tokens do texto dos especialistas (não do router estruturado).
                    if isinstance(msg, AIMessageChunk) and meta.get("langgraph_node") == "agent" and msg.text:
                        yield _sse({"type": "token", "text": msg.text})
                    continue
                for node, output in chunk.items():
                    if node == "__interrupt__" or not isinstance(output, dict):
                        continue
                    # Com subgraphs=True, os passos chegam de DENTRO do subgrafo e, de
                    # novo, quando o node do especialista termina no grafo pai. Ignoramos
                    # o resumo do pai para não duplicar eventos.
                    if not _ns and node in SPECIALISTS:
                        continue
                    if output.get("intent"):
                        yield _sse({"type": "step", "node": node, "intent": output["intent"]})
                    for m in output.get("messages", []):
                        for c in getattr(m, "tool_calls", None) or []:
                            yield _sse({"type": "step", "node": node, "tool_call": c["name"], "args": c["args"]})
                        if m.type == "tool":
                            yield _sse({"type": "step", "node": node, "tool_result": m.name})
        except Exception as exc:  # erro vira evento, não conexão quebrada
            yield _sse({"type": "error", **_erro(_registrar_falha(exc))})
            return

        state = graph.get_state(cfg)
        if state.interrupts:
            yield _sse({"type": "interrupt", "thread_id": thread_id, "pendente": state.interrupts[0].value})
        else:
            last = state.values["messages"][-1]
            yield _sse({"type": "answer", "thread_id": thread_id, "text": last.text})
    yield _sse({"type": "done", "metrics": asdict(metrics)})


def _stream_response(gen: Iterator[str], acesso: Acesso) -> StreamingResponse:
    resposta = StreamingResponse(
        _em_um_contexto(gen),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
    if acesso.dono != SERVICO:
        gravar_cookie(resposta, acesso.dono)
    return resposta


def _estado(request: Request, acesso: Acesso, thread_id: str):
    """O que está salvo. Para o visitante, o que não existe e o que é de outro dão o mesmo 404."""
    runtime = request.app.state.runtime
    ident = acesso.interno(thread_id)
    if acesso.dono != SERVICO and not runtime.store.conversa_existe(ident):
        _recusar("nao_encontrada")
    return runtime.leitura.get_state({"configurable": {"thread_id": ident}})


@app.get("/health")
def health():
    return {"ok": True, "backend": config.BACKEND, "ao_vivo": config.problema_para_publicar() is None}


@app.get("/", include_in_schema=False)
def index(accept_language: str = Header(default="")):
    idioma = "pt" if accept_language.lower().startswith("pt") else "en"
    return RedirectResponse(f"/{idioma}", status_code=307, headers={"Vary": "Accept-Language"})


@app.get("/manutencao", include_in_schema=False)
def manutencao(request: Request):
    """Aberta de propósito: só apaga o que já venceu, o mesmo que cada conversa nova faz."""
    if config.problema_para_publicar() is None:
        request.app.state.runtime.limpar()
    return {"ok": True}


@app.post("/chat")
def chat(body: ChatIn, request: Request, acesso: Acesso = Depends(quem_conversa)):
    runtime = request.app.state.runtime
    thread_id = body.thread_id or str(uuid.uuid4())
    if body.thread_id:
        estado = _estado(request, acesso, thread_id)
        if estado.interrupts:
            _recusar("aguarda_decisao")
        enviadas = sum(m.type == "human" for m in estado.values.get("messages", []))
        if acesso.dono != SERVICO and enviadas >= config.MENSAGENS_POR_CONVERSA:
            _recusar("conversa_longa")
    elif acesso.dono != SERVICO:
        runtime.limpar()
        try:
            runtime.store.registrar_conversa(acesso.interno(thread_id), acesso.dono, hash_do_ip(request))
        except LimiteAtingido:
            _recusar("muitas_conversas")
    # Mascarar aqui, e não só no guardrail do grafo: o LangGraph grava a entrada antes do primeiro node.
    payload = {"messages": [HumanMessage(mask_pii(body.message)[0])]}
    grafo = runtime.grafo(acesso.dono, acesso.chave)
    return _stream_response(_run_stream(grafo, payload, acesso, thread_id), acesso)


@app.post("/chat/{thread_id}/decisao")
def decisao(thread_id: ThreadId, body: DecisaoIn, request: Request, acesso: Acesso = Depends(quem_conversa)):
    if not _estado(request, acesso, thread_id).interrupts:
        _recusar("sem_pendencia")
    resposta = {
        "decisao": body.decisao,
        "args": {nome: mask_pii(valor)[0] for nome, valor in body.args.items()},
        "motivo": mask_pii(body.motivo)[0],
    }
    grafo = request.app.state.runtime.grafo(acesso.dono, acesso.chave)
    return _stream_response(_run_stream(grafo, Command(resume=resposta), acesso, thread_id), acesso)


@app.get("/threads/{thread_id}")
def thread(thread_id: ThreadId, request: Request, acesso: Acesso = Depends(quem_le)):
    state = _estado(request, acesso, thread_id)
    msgs = [
        {"role": m.type, "text": m.text}
        for m in state.values.get("messages", [])
        if m.type in ("human", "ai") and m.text
    ]
    pendente = state.interrupts[0].value if state.interrupts else None
    return {"thread_id": thread_id, "messages": msgs, "pendente": pendente}


@app.get("/tickets")
def tickets(request: Request, acesso: Acesso = Depends(quem_le)):
    return request.app.state.runtime.store.listar_tickets(acesso.dono)


@app.get("/pt", include_in_schema=False)
@app.get("/en", include_in_schema=False)
def case(request: Request):
    return HTMLResponse(paginas.case(request.url.path[1:]), headers=paginas.CABECALHOS)


@app.get("/demo", include_in_schema=False)
def demo():
    return HTMLResponse(paginas.demo(), headers=paginas.CABECALHOS)
