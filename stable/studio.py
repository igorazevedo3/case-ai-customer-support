# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Ponto de entrada do LangGraph Studio (ver langgraph.json).

Backend em memória e sem checkpointer: o servidor do Studio injeta a própria
persistência. Indexa as políticas no start (custa uma fração de centavo).
"""

from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import OpenAIEmbeddings

from stable import config, rag
from stable.graph import build_graph
from stable.store import SERVICO, MemoryStore
from stable.tools import make_tools

_store = MemoryStore()
_vectorstore = InMemoryVectorStore(OpenAIEmbeddings(model=config.EMBEDDING_MODEL))
rag.ingest(_vectorstore)

graph = build_graph(make_tools(_store, _vectorstore, SERVICO))
