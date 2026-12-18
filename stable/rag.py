# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""RAG do Estável: mesma ingestão do Beta, vector store intercambiável.

Qualquer `VectorStore` do LangChain serve (InMemoryVectorStore, PGVector...),
porque todos expõem a mesma interface: add_documents / similarity_search.
"""

from langchain_core.vectorstores import VectorStore

from beta.rag import load_documents  # reuso: mesmo chunking por seção do Beta


def ingest(store: VectorStore) -> int:
    """Indexa as políticas. Ids estáveis tornam a reindexação idempotente."""
    docs = load_documents()
    ids = [f"{d.metadata['fonte']}#{d.metadata['secao']}" for d in docs]
    try:
        store.delete(ids=ids)  # remove versão antiga dos mesmos chunks, se houver
    except (NotImplementedError, ValueError):
        pass
    store.add_documents(docs, ids=ids)
    return len(docs)


def is_empty(store: VectorStore) -> bool:
    return not store.similarity_search("entrega", k=1)
