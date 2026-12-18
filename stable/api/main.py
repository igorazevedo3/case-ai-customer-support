# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""API HTTP do agente (FastAPI).

Rodar:  uv run uvicorn stable.api.main:app --reload
Docs interativas (Swagger): http://127.0.0.1:8000/docs
Chat web: http://127.0.0.1:8000/

Endpoints:
  POST /chat                         envia mensagem (resposta em streaming SSE)
  POST /chat/{thread_id}/decisao     aprova/edita/rejeita ação pendente (SSE)
  GET  /threads/{thread_id}          histórico + ação pendente
  GET  /tickets                      tickets abertos
  GET  /health                       liveness (sem autenticação)

STREAMING (SSE): em vez de esperar a resposta inteira, mandamos eventos à
medida que o grafo anda — passos, tokens do texto, pedido de aprovação e,
no fim, métricas de custo/latência. A pessoa vê o agente "pensando".
"""

import json
import logging
import secrets
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.messages import AIMessageChunk, HumanMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from stable import config
from stable.graph import SPECIALISTS
from stable.observability import track_turn
from stable.runtime import open_runtime

logging.basicConfig(level=logging.INFO)
STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Abre o runtime (banco, índice, grafo) no start e fecha no shutdown."""
    with open_runtime() as runtime:
        app.state.runtime = runtime
        yield


app = FastAPI(title="Lojinha Pixel — Agente de Suporte", version="1.0.0", lifespan=lifespan)


def require_api_key(x_api_key: str = Header(default="")) -> None:
    # compare_digest: comparação em tempo constante (evita timing attack).
    if not secrets.compare_digest(x_api_key, config.API_KEY):
        raise HTTPException(status_code=401, detail="API key inválida (header X-API-Key)")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None


class DecisaoIn(BaseModel):
    decisao: Literal["aprovar", "editar", "rejeitar"]
    args: dict = Field(default_factory=dict)
    motivo: str = ""


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


def _run_stream(graph, payload, thread_id: str) -> Iterator[str]:
    """Roda o grafo e traduz o que acontece em eventos SSE."""
    with track_turn(thread_id) as (callback, metrics):
        cfg = {
            "configurable": {"thread_id": thread_id},
            "callbacks": [callback],
            # Metadados e tags aparecem no LangSmith: filtre traces por conversa.
            "metadata": {"thread_id": thread_id, "app": "stable"},
            "tags": ["stable"],
        }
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
            logging.exception("falha no turno")
            yield _sse({"type": "error", "detail": str(exc)})
            return

        state = graph.get_state(cfg)
        if state.interrupts:
            yield _sse({"type": "interrupt", "thread_id": thread_id, "pendente": state.interrupts[0].value})
        else:
            last = state.values["messages"][-1]
            yield _sse({"type": "answer", "thread_id": thread_id, "text": last.text})
    yield _sse({"type": "done", "metrics": asdict(metrics)})


def _stream_response(gen: Iterator[str]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health():
    return {"ok": True, "backend": config.BACKEND}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.post("/chat", dependencies=[Depends(require_api_key)])
def chat(body: ChatIn, request: Request):
    graph = request.app.state.runtime.graph
    thread_id = body.thread_id or str(uuid.uuid4())
    cfg = {"configurable": {"thread_id": thread_id}}
    if graph.get_state(cfg).interrupts:
        raise HTTPException(409, "Há uma ação aguardando aprovação nesta conversa. Use /decisao.")
    payload = {"messages": [HumanMessage(body.message)]}
    return _stream_response(_run_stream(graph, payload, thread_id))


@app.post("/chat/{thread_id}/decisao", dependencies=[Depends(require_api_key)])
def decisao(thread_id: str, body: DecisaoIn, request: Request):
    graph = request.app.state.runtime.graph
    if not graph.get_state({"configurable": {"thread_id": thread_id}}).interrupts:
        raise HTTPException(409, "Nenhuma ação pendente nesta conversa.")
    payload = Command(resume=body.model_dump())
    return _stream_response(_run_stream(graph, payload, thread_id))


@app.get("/threads/{thread_id}", dependencies=[Depends(require_api_key)])
def thread(thread_id: str, request: Request):
    state = request.app.state.runtime.graph.get_state({"configurable": {"thread_id": thread_id}})
    msgs = [
        {"role": m.type, "text": m.text}
        for m in state.values.get("messages", [])
        if m.type in ("human", "ai") and m.text
    ]
    pendente = state.interrupts[0].value if state.interrupts else None
    return {"thread_id": thread_id, "messages": msgs, "pendente": pendente}


@app.get("/tickets", dependencies=[Depends(require_api_key)])
def tickets(request: Request):
    return request.app.state.runtime.store.listar_tickets()
