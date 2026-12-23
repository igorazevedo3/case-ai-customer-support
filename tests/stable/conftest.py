# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Fixtures do Estável: runtime em memória com LLM e embeddings falsos (grátis)."""

import os

os.environ.setdefault("OPENAI_API_KEY", "sk-teste-falso")
os.environ["LANGSMITH_TRACING"] = "false"
# Os testes não herdam a configuração de quem roda: sem limites e fora da Vercel.
os.environ["STABLE_API_KEY"] = "chave-de-teste"
for nome in ("STABLE_BACKEND", "LIMITES_DEMO", "SEGREDO_DEMO", "VERCEL"):
    os.environ.pop(nome, None)

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from stable import config
from stable.runtime import memory_runtime
from tests.beta.conftest import FakeAgent, FakeTriage, tool_call  # noqa: F401  (reuso)

FAKE_EMBEDDINGS = DeterministicFakeEmbedding(size=64)


@pytest.fixture
def make_runtime():
    """Fábrica: make_runtime("pedido", pedidos=FakeAgent(...)) -> Runtime."""
    abertos = []

    def _make(intent: str = "pedido", **agents):
        defaults = {name: FakeAgent() for name in ("pedidos", "politicas", "reclamacoes")}
        ctx = memory_runtime(
            embeddings=FAKE_EMBEDDINGS,
            router_model=FakeTriage(intent),
            agent_models={**defaults, **agents},
        )
        abertos.append(ctx)
        return ctx.__enter__()

    yield _make
    for ctx in abertos:
        ctx.__exit__(None, None, None)


@pytest.fixture
def banco_dividido():
    """O banco com a tabela de outro sistema e com o usuário que o usuario.sql cria."""
    import psycopg

    pasta = Path(config.__file__).parent
    apagar = """drop schema if exists outro_sistema cascade;
        do $$ begin if exists (select from pg_roles where rolname = 'suporte_app') then
            drop owned by suporte_app; drop role suporte_app; end if; end $$"""
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as conn:
        conn.execute(apagar)
        conn.execute("create schema outro_sistema; create table outro_sistema.segredos (x int)")
        conn.execute((pasta / "schema.sql").read_text(encoding="utf-8"))
        cur = conn.execute((pasta / "usuario.sql").read_text(encoding="utf-8"))
        while cur.nextset():
            pass
        senha, de_fora = cur.fetchone()
        assert de_fora == 0
        partes = urlsplit(config.DATABASE_URL)
        yield f"postgresql://suporte_app:{senha}@{partes.hostname}:{partes.port}{partes.path}"
        conn.execute(apagar)
