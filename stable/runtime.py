# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Monta o "runtime": store + vector store + checkpointer + grafo, por backend.

É o único lugar que sabe qual infraestrutura está em uso. API, evals e
testes pedem um runtime e recebem a mesma interface, seja Postgres ou memória.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from langchain_core.vectorstores import InMemoryVectorStore, VectorStore
from langchain_openai import OpenAIEmbeddings
from langgraph.checkpoint.memory import InMemorySaver

from stable import config, rag
from stable.graph import build_graph
from stable.store import MemoryStore, Store
from stable.tools import make_tools


@dataclass
class Runtime:
    store: Store
    vectorstore: VectorStore
    graph: object  # CompiledStateGraph


def _embeddings():
    return OpenAIEmbeddings(model=config.EMBEDDING_MODEL)


@contextmanager
def memory_runtime(embeddings=None, **graph_kwargs) -> Iterator[Runtime]:
    store = MemoryStore()
    vectorstore = InMemoryVectorStore(embeddings or _embeddings())
    rag.ingest(vectorstore)
    graph = build_graph(make_tools(store, vectorstore), checkpointer=InMemorySaver(), **graph_kwargs)
    yield Runtime(store, vectorstore, graph)


@contextmanager
def postgres_runtime(database_url: str | None = None, embeddings=None, **graph_kwargs) -> Iterator[Runtime]:
    # Imports aqui: quem usa só o backend de memória não precisa de Postgres.
    from langchain_postgres import PGVector
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from stable.store import PostgresStore

    url = database_url or config.DATABASE_URL
    # autocommit + dict_row são exigências do PostgresSaver.
    with ConnectionPool(url, max_size=10, kwargs={"autocommit": True, "row_factory": dict_row}) as pool:
        store = PostgresStore(pool)
        store.setup()

        checkpointer = PostgresSaver(pool)
        checkpointer.setup()  # cria as tabelas de checkpoint (idempotente)

        vectorstore = PGVector(
            embeddings=embeddings or _embeddings(),
            # PGVector usa SQLAlchemy: o prefixo indica o driver psycopg 3.
            connection=url.replace("postgresql://", "postgresql+psycopg://", 1),
            collection_name="politicas",
            embedding_length=config.EMBEDDING_DIM,
            use_jsonb=True,
        )
        if rag.is_empty(vectorstore):
            rag.ingest(vectorstore)

        graph = build_graph(make_tools(store, vectorstore), checkpointer=checkpointer, **graph_kwargs)
        yield Runtime(store, vectorstore, graph)


def open_runtime(backend: str | None = None, **kwargs):
    backend = backend or config.BACKEND
    if backend == "postgres":
        return postgres_runtime(**kwargs)
    if backend == "memory":
        return memory_runtime(**kwargs)
    raise ValueError(f"STABLE_BACKEND inválido: {backend!r} (use 'memory' ou 'postgres')")
