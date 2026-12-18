# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""RAG (Retrieval-Augmented Generation): busca semântica nas políticas da loja.

Pipeline em 2 fases:

  INGESTÃO (uma vez, ou quando os docs mudam)
    markdown -> chunks (pedaços) -> embeddings (vetores) -> Chroma (disco)

  CONSULTA (a cada pergunta)
    pergunta -> embedding -> vizinhos mais próximos no Chroma -> chunks relevantes

Diferença para a FAQ do Alfa: a busca é por SIGNIFICADO, não por palavra.
"Quero meu dinheiro de volta" encontra a política de reembolso mesmo sem
conter a palavra "reembolso".

Rodar a ingestão manualmente:  uv run python -m beta.rag
"""

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings

from beta import config

COLLECTION = "politicas"


def load_documents() -> list[Document]:
    """CHUNKING: divide cada markdown pelos títulos '## '.

    Cada seção vira um chunk com metadados de origem (arquivo e seção), que
    usamos para CITAR A FONTE na resposta. Chunk pequeno e coeso = busca mais
    precisa. (Para docs grandes e sem estrutura, usaríamos um text splitter
    por tamanho com sobreposição.)
    """
    docs = []
    for path in sorted(config.KNOWLEDGE_DIR.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        titulo_doc = lines[0].lstrip("# ").strip()
        secao, corpo = None, []

        def flush():
            if secao and corpo:
                texto = f"{titulo_doc} — {secao}\n" + "\n".join(corpo).strip()
                docs.append(
                    Document(page_content=texto, metadata={"fonte": path.name, "secao": secao})
                )

        for line in lines[1:]:
            if line.startswith("## "):
                flush()
                secao, corpo = line[3:].strip(), []
            elif line.strip():
                corpo.append(line)
        flush()
    return docs


def get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=OpenAIEmbeddings(model=config.EMBEDDING_MODEL),
        persist_directory=str(config.CHROMA_DIR),
    )


def ingest() -> int:
    """(Re)indexa tudo. Ids estáveis (fonte#secao) tornam a operação idempotente."""
    store = get_vectorstore()
    store.reset_collection()  # apaga o índice antigo (docs podem ter mudado)
    docs = load_documents()
    store.add_documents(docs, ids=[f"{d.metadata['fonte']}#{d.metadata['secao']}" for d in docs])
    return len(docs)


def ensure_index() -> None:
    """Indexa na primeira execução, se o índice estiver vazio."""
    if not get_vectorstore().get(limit=1)["ids"]:
        print(f"(indexando políticas... {ingest()} chunks)")


def search(query: str, k: int = 3) -> list[Document]:
    return get_vectorstore().similarity_search(query, k=k)


if __name__ == "__main__":
    print(f"{ingest()} chunks indexados em {config.CHROMA_DIR}")
    for doc in search("quero meu dinheiro de volta, paguei no pix"):
        print("-", doc.metadata, "|", doc.page_content[:80].replace("\n", " "))
