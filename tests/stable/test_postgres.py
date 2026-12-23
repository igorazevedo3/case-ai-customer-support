# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Testes de integração com Postgres + pgvector de verdade.

Rodam no CI (GitHub Actions sobe um Postgres como serviço). Localmente são
pulados, a menos que exista um banco:
    STABLE_PG_TESTS=1 DATABASE_URL=postgresql://... uv run pytest tests/stable/test_postgres.py
"""

import os
import uuid
from pathlib import Path

import psycopg
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import AIMessage
from langgraph.types import Command

from stable import config
from stable.config import EMBEDDING_DIM
from stable.runtime import postgres_runtime
from stable.store import SERVICO

from .conftest import FakeAgent, FakeTriage, tool_call

pytestmark = pytest.mark.skipif(
    os.getenv("STABLE_PG_TESTS") != "1", reason="defina STABLE_PG_TESTS=1 e DATABASE_URL"
)

# Mesma dimensão do modelo real, porque a coluna vector do pgvector tem tamanho fixo.
EMB = DeterministicFakeEmbedding(size=EMBEDDING_DIM)


def _runtime(intent="pedido", **agents):
    defaults = {n: FakeAgent() for n in ("pedidos", "politicas", "reclamacoes")}
    return postgres_runtime(embeddings=EMB, router_model=FakeTriage(intent), agent_models={**defaults, **agents})


def test_store_setup_idempotente_e_tipos():
    with _runtime() as rt:
        rt.store.setup()  # 2ª vez: não pode falhar nem duplicar
        pedido = rt.store.get_pedido("1002")
        assert pedido["cliente"] == "Bruno Lima"
        assert pedido["itens"] == ["Teclado Mecânico K7", "Mouse Gamer M3"]
        assert pedido["valor"] == 589.80 and pedido["previsao_entrega"] == "2026-12-20"
        assert rt.store.get_pedido("1003")["previsao_entrega"] is None
        assert rt.store.get_pedido("9999") is None


def test_pgvector_indexa_e_busca_com_metadados():
    with _runtime() as rt:
        docs = rt.vectorstore.similarity_search("reembolso pix", k=3)
        assert len(docs) == 3
        assert all("fonte" in d.metadata for d in docs)


def test_aprovacao_sobrevive_a_reinicio_do_servico():
    """O checkpoint fica no Postgres: pausa num processo, retoma em outro."""
    thread = {"configurable": {"thread_id": f"pg-{uuid.uuid4()}"}}
    pedido_call = tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso pg"})

    with _runtime("reclamacao", reclamacoes=FakeAgent(pedido_call)) as rt:
        antes = len(rt.store.listar_tickets(SERVICO))
        rt.graph.invoke({"messages": [{"role": "user", "content": "1004 atrasou"}]}, thread)
        assert rt.graph.get_state(thread).interrupts

    # "Reinício": runtime novo, pool novo, grafo novo. Só o banco é o mesmo.
    with _runtime("reclamacao", reclamacoes=FakeAgent(AIMessage("Ticket aberto."))) as rt:
        assert rt.graph.get_state(thread).interrupts, "a pausa deveria estar salva no Postgres"
        out = rt.graph.invoke(Command(resume={"decisao": "aprovar"}), thread)
        assert out["messages"][-1].content == "Ticket aberto."
        tickets = rt.store.listar_tickets(SERVICO)
        assert len(tickets) == antes + 1 and tickets[-1]["motivo"] == "atraso pg"


@pytest.fixture
def banco_dividido():
    """O banco com a tabela de outro sistema e com o usuário que o usuario.sql cria."""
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
        yield psycopg.conninfo.make_conninfo(config.DATABASE_URL, user="suporte_app", password=senha)
        conn.execute(apagar)


def test_usuario_da_demo_atende_uma_visita_e_so_alcanca_o_suporte(monkeypatch, banco_dividido):
    monkeypatch.setattr(config, "NA_VERCEL", True)  # publicado, o serviço não cria tabela
    dono = f"visita-{uuid.uuid4()}"
    thread = {"configurable": {"thread_id": f"{dono}:1"}}
    chamada = FakeAgent(tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}), AIMessage("Aberto."))
    with postgres_runtime(
        banco_dividido, embeddings=EMB, router_model=FakeTriage("reclamacao"),
        agent_models={"pedidos": FakeAgent(), "politicas": FakeAgent(), "reclamacoes": chamada},
    ) as rt:
        rt.store.registrar_conversa(f"{dono}:1", dono, "ip")
        grafo = rt.grafo(dono, "sk-teste-0123456789abcdef")
        grafo.invoke({"messages": [{"role": "user", "content": "1004 atrasou"}]}, thread)
        grafo.invoke(Command(resume={"decisao": "aprovar"}), thread)
        assert [t["motivo"] for t in rt.store.listar_tickets(dono)] == ["atraso"]
        rt.limpar()
        rt.checkpointer.delete_thread(f"{dono}:1")
        rt.store.apagar_conversa(f"{dono}:1")
        for proibido in ("select * from outro_sistema.segredos", "create table suporte.nova (x int)",
                         "update suporte.pedidos set valor = 0"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), psycopg.connect(banco_dividido) as conn:
                conn.execute(proibido)
