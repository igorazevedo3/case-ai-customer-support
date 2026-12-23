# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

from beta import db, rag
from beta.tools import abrir_ticket, buscar_politicas, consultar_pedido


def test_consultar_pedido_existente_aceita_hashtag():
    assert "Bruno Lima" in consultar_pedido.invoke({"pedido_id": "#1002"})


def test_consultar_pedido_inexistente():
    assert "não encontrado" in consultar_pedido.invoke({"pedido_id": "9999"})


def test_abrir_ticket_recusa_pedido_inexistente():
    """Regressão do bug do Alfa: ticket para pedido que não existe."""
    resultado = abrir_ticket.invoke({"pedido_id": "9999", "motivo": "não chegou"})
    assert "NÃO foi aberto" in resultado
    assert db.listar_tickets() == []


def test_abrir_ticket_cria_no_banco():
    resultado = abrir_ticket.invoke({"pedido_id": "1004", "motivo": "atraso"})
    assert "TCK-0001" in resultado
    assert db.listar_tickets()[0]["pedido_id"] == "1004"


def test_buscar_politicas_cita_fonte(monkeypatch):
    doc = Document(page_content="Pix: devolvido na mesma chave.", metadata={"fonte": "reembolso.md"})
    monkeypatch.setattr(rag, "search", lambda q, k=3: [doc])
    assert buscar_politicas.invoke({"pergunta": "reembolso pix"}).startswith("[reembolso.md]")


def test_chunking_por_secao_com_metadados():
    docs = rag.load_documents()
    fontes = {d.metadata["fonte"] for d in docs}
    assert fontes == {"entrega.md", "trocas.md", "reembolso.md", "pagamento.md", "garantia.md"}
    pix = [d for d in docs if d.metadata == {"fonte": "reembolso.md", "secao": "Pix"}]
    assert pix and "mesma chave Pix" in pix[0].page_content


def test_indice_salvo_em_arquivo_e_lido_de_volta(monkeypatch):
    monkeypatch.setattr(rag, "_embeddings", lambda: DeterministicFakeEmbedding(size=64))
    rag.ensure_index()
    pix = next(d for d in rag.load_documents() if "Pix" in d.page_content)
    achado = rag.search(pix.page_content, k=1)[0]
    assert achado.page_content == pix.page_content and achado.metadata == pix.metadata
