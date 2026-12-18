# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Testes da API: autenticação, streaming SSE e fluxo de aprovação via HTTP."""

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from stable import config
from stable.api import main
from stable.runtime import memory_runtime

from .conftest import FAKE_EMBEDDINGS, FakeAgent, FakeTriage, tool_call

HEADERS = {"X-API-Key": config.API_KEY}


def _client(monkeypatch, intent, **agents):
    defaults = {n: FakeAgent() for n in ("pedidos", "politicas", "reclamacoes")}
    monkeypatch.setattr(
        main,
        "open_runtime",
        lambda: memory_runtime(
            embeddings=FAKE_EMBEDDINGS, router_model=FakeTriage(intent), agent_models={**defaults, **agents}
        ),
    )
    return TestClient(main.app)


def _events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_health_sem_auth(monkeypatch):
    with _client(monkeypatch, "pedido") as client:
        assert client.get("/health").json()["ok"] is True


def test_chat_exige_api_key(monkeypatch):
    with _client(monkeypatch, "pedido") as client:
        assert client.post("/chat", json={"message": "oi"}).status_code == 401


def test_chat_stream_com_passos_resposta_e_metricas(monkeypatch):
    pedidos = FakeAgent(tool_call("consultar_pedido", {"pedido_id": "1002"}), AIMessage("Em transporte."))
    with _client(monkeypatch, "pedido", pedidos=pedidos) as client:
        events = _events(client.post("/chat", json={"message": "status 1002"}, headers=HEADERS))

    tipos = [e["type"] for e in events]
    assert {"type": "step", "node": "router", "intent": "pedido"} in events
    # Exatamente 1 evento por tool call (sem duplicar o resumo do subgrafo).
    assert sum(e.get("tool_call") == "consultar_pedido" for e in events) == 1
    assert events[-2]["type"] == "answer" and events[-2]["text"] == "Em transporte."
    assert tipos[-1] == "done" and "latency_ms" in events[-1]["metrics"]


def test_fluxo_de_aprovacao_via_http(monkeypatch):
    reclamacoes = FakeAgent(
        tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}), AIMessage("Ticket aberto.")
    )
    with _client(monkeypatch, "reclamacao", reclamacoes=reclamacoes) as client:
        events = _events(client.post("/chat", json={"message": "1004 atrasou", "thread_id": "t9"}, headers=HEADERS))
        assert events[-2]["type"] == "interrupt"
        assert events[-2]["pendente"]["acoes"][0]["tool"] == "abrir_ticket"

        # Nova mensagem com ação pendente é recusada (409)...
        assert client.post("/chat", json={"message": "oi", "thread_id": "t9"}, headers=HEADERS).status_code == 409
        # ...e decisão inválida é barrada pela validação (422).
        assert client.post("/chat/t9/decisao", json={"decisao": "talvez"}, headers=HEADERS).status_code == 422

        events = _events(client.post("/chat/t9/decisao", json={"decisao": "aprovar"}, headers=HEADERS))
        assert events[-2] == {"type": "answer", "thread_id": "t9", "text": "Ticket aberto."}
        assert client.get("/tickets", headers=HEADERS).json()[0]["pedido_id"] == "1004"
        historico = client.get("/threads/t9", headers=HEADERS).json()
        assert historico["pendente"] is None
        assert historico["messages"][0] == {"role": "human", "text": "1004 atrasou"}


def test_decisao_sem_pendencia_retorna_409(monkeypatch):
    with _client(monkeypatch, "saudacao") as client:
        client.post("/chat", json={"message": "oi", "thread_id": "t1"}, headers=HEADERS)
        assert client.post("/chat/t1/decisao", json={"decisao": "aprovar"}, headers=HEADERS).status_code == 409


@pytest.mark.parametrize("path", ["/threads/x", "/tickets"])
def test_endpoints_de_leitura_exigem_auth(monkeypatch, path):
    with _client(monkeypatch, "pedido") as client:
        assert client.get(path).status_code == 401
