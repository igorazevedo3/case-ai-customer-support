# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Fixtures dos testes do Beta.

Os testes NÃO chamam a OpenAI: usamos modelos falsos com respostas roteirizadas.
Isso torna os testes grátis, rápidos e determinísticos. Qualidade do LLM de
verdade é medida pelos evals (beta/evals), não aqui.
"""

import os

# Precisa vir ANTES de importar `beta`: o config lê o ambiente no import.
os.environ["OPENAI_API_KEY"] = "sk-teste-falso"
os.environ["LANGSMITH_TRACING"] = "false"

import pytest
from langchain_core.messages import AIMessage

from beta import config
from beta.state import Triage


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path, monkeypatch):
    """Cada teste usa um banco SQLite novo em pasta temporária."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "loja.db")
    monkeypatch.setattr(config, "INDEX_PATH", tmp_path / "politicas.json")


class FakeTriage:
    """Imita llm.with_structured_output(Triage): sempre devolve a intenção dada."""

    def __init__(self, intent: str):
        self.intent = intent

    def invoke(self, messages):
        return Triage(intent=self.intent, justificativa="teste")


class FakeAgent:
    """Imita llm.bind_tools(...): devolve as AIMessages roteirizadas, em ordem."""

    def __init__(self, *respostas: AIMessage):
        self.respostas = list(respostas)
        self.chamadas = []  # o que o agente recebeu em cada chamada

    def invoke(self, messages):
        self.chamadas.append(messages)
        return self.respostas.pop(0)


def tool_call(name: str, args: dict, call_id: str = "c1") -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])
