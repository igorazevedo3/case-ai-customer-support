# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Monta o "runtime": store + checkpointer + grafo, por backend.

É o único lugar que sabe qual infraestrutura está em uso. API, evals e
testes pedem um runtime e recebem a mesma interface, seja Postgres ou memória.

O grafo é montado por DONO e por CHAVE. As tools já nascem presas ao dono, e o
modelo, à chave de quem paga: nada disso passa pelo estado nem pela configuração
do LangGraph, que são gravados no banco.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cached_property
from threading import Lock

from langchain.chat_models import init_chat_model
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore
from langchain_openai import OpenAIEmbeddings
from langgraph.checkpoint.memory import InMemorySaver

from stable import config, rag
from stable.graph import SPECIALISTS, build_graph
from stable.store import SERVICO, MemoryStore, Store
from stable.tools import make_tools
from stable.visitante import ModeloSeguro, PoliticasDoVisitante


def _embeddings():
    return OpenAIEmbeddings(model=config.EMBEDDING_MODEL)


def _embeddings_do_visitante(chave: str):
    # Trechos curtos: dispensa contar tokens, o que baixaria um arquivo da internet.
    return OpenAIEmbeddings(model=config.EMBEDDING_MODEL, api_key=chave, check_embedding_ctx_length=False)


@dataclass
class Runtime:
    store: Store
    checkpointer: object
    abrir_indice: Callable[[], VectorStore]
    embeddings: object = None  # falso, nos testes
    graph_kwargs: dict = field(default_factory=dict)  # modelos falsos, nos testes
    _vetores: dict = field(default_factory=dict)
    _trava: Lock = field(default_factory=Lock)

    @cached_property
    def vectorstore(self) -> VectorStore:
        """Índice do serviço, aberto só no primeiro uso: a demo pública não precisa dele."""
        return self.abrir_indice()

    @cached_property
    def graph(self):
        """Grafo do próprio serviço (evals, X-API-Key), com a chave do ambiente."""
        return self._montar(SERVICO, self.vectorstore, lambda: init_chat_model(config.MODEL))

    def grafo(self, dono: str, chave: str | None = None):
        """Grafo de quem está pedindo. O visitante só passa daqui com a própria chave."""
        if dono == SERVICO:
            return self.graph
        if not chave:
            raise ValueError("visitante sem chave")
        politicas = PoliticasDoVisitante(
            self.embeddings or _embeddings_do_visitante(chave), self._vetores, self._trava
        )
        return self._montar(dono, politicas, lambda: init_chat_model(config.MODEL, api_key=chave, timeout=60))

    @cached_property
    def leitura(self):
        """Mesmo grafo, sem modelo: lê o que está salvo e não consegue chamar o LLM."""
        nenhum = {nome: None for nome in SPECIALISTS}
        return build_graph(
            make_tools(self.store, None, SERVICO), self.checkpointer, router_model=object(), agent_models=nenhum
        )

    def _montar(self, dono: str, politicas, criar_llm):
        return build_graph(
            make_tools(self.store, politicas, dono),
            self.checkpointer,
            criar_llm=lambda: ModeloSeguro(criar_llm()),
            **self.graph_kwargs,
        )

    def limpar(self) -> None:
        """Apaga o que os visitantes deixaram há mais de 24 horas."""
        for ident in self.store.conversas_vencidas():
            self.checkpointer.delete_thread(ident)
            self.store.apagar_conversa(ident)
        self.store.apagar_tickets_vencidos()


@contextmanager
def memory_runtime(embeddings=None, **graph_kwargs) -> Iterator[Runtime]:
    def indice():
        vectorstore = InMemoryVectorStore(embeddings or _embeddings())
        rag.ingest(vectorstore)
        return vectorstore

    yield Runtime(MemoryStore(), InMemorySaver(), indice, embeddings, graph_kwargs)


@contextmanager
def postgres_runtime(database_url: str | None = None, embeddings=None, **graph_kwargs) -> Iterator[Runtime]:
    # Imports aqui: quem usa só o backend de memória não precisa de Postgres.
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from stable.store import PostgresStore

    url = database_url or config.DATABASE_URL

    def indice():
        from langchain_postgres import PGVector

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
        return vectorstore

    # autocommit + dict_row são exigências do PostgresSaver. Sem conexão mínima e com
    # conferência antes do uso, porque a função da Vercel congela entre requisições.
    with ConnectionPool(
        url,
        min_size=0,
        max_size=4 if config.NA_VERCEL else 10,
        max_idle=60,
        timeout=15,
        check=ConnectionPool.check_connection,
        configure=lambda conn: conn.execute("SET search_path TO suporte") and None,
        kwargs={"autocommit": True, "row_factory": dict_row, "connect_timeout": 10},
    ) as pool:
        store = PostgresStore(pool)
        checkpointer = PostgresSaver(pool)
        if not config.NA_VERCEL:
            # Publicado, quem cria as tabelas é o schema.sql, rodado por uma pessoa.
            store.setup()
            checkpointer.setup()  # só age se o pacote tiver migração mais nova que o schema.sql
        yield Runtime(store, checkpointer, indice, embeddings, graph_kwargs)


def open_runtime(backend: str | None = None, **kwargs):
    backend = backend or config.BACKEND
    if backend == "postgres":
        return postgres_runtime(**kwargs)
    if backend == "memory":
        return memory_runtime(**kwargs)
    raise ValueError(f"STABLE_BACKEND inválido: {backend!r} (use 'memory' ou 'postgres')")
