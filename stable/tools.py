# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Tools do Estável, criadas por FÁBRICA (injeção de dependência).

No Beta, as tools importavam o banco direto. Aqui elas recebem o `Store` e o
`VectorStore` como parâmetro: a mesma tool funciona com Postgres em produção
e com memória nos testes. É o que permite testar sem infraestrutura.
"""

from langchain.tools import tool
from langchain_core.tools import BaseTool
from langchain_core.vectorstores import VectorStore

from stable.store import Store


def _normalizar(pedido_id: str) -> str:
    return pedido_id.strip().lstrip("#")


def make_tools(store: Store, vectorstore: VectorStore, dono: str) -> dict[str, BaseTool]:
    """`dono` vem de quem fez a requisição, nunca do LLM: por isso não é argumento da tool."""

    @tool
    def consultar_pedido(pedido_id: str) -> str:
        """Consulta status, itens, valor e previsão de entrega de um pedido pelo número (ex.: "1002")."""
        pedido = store.get_pedido(_normalizar(pedido_id))
        if pedido is None:
            return f"Pedido {pedido_id} não encontrado. Peça ao cliente para conferir o número."
        return str(pedido)

    @tool
    def buscar_politicas(pergunta: str) -> str:
        """Busca nas políticas da loja: entrega, frete, trocas, reembolso, pagamento e garantia."""
        docs = vectorstore.similarity_search(pergunta, k=3)
        if not docs:
            return "Nenhuma política relevante encontrada."
        return "\n\n".join(f"[{d.metadata['fonte']}] {d.page_content}" for d in docs)

    @tool
    def abrir_ticket(pedido_id: str, motivo: str) -> str:
        """Abre chamado para a equipe humana quando o problema exige ação manual (defeito, atraso, extravio, cobrança)."""
        pedido_id = _normalizar(pedido_id)
        if store.get_pedido(pedido_id) is None:
            return f"Erro: pedido {pedido_id} não existe. Ticket NÃO foi aberto."
        ticket_id = store.criar_ticket(dono, pedido_id, motivo)
        return f"Ticket TCK-{ticket_id:04d} aberto para o pedido {pedido_id}. Prazo de resposta: 24h."

    return {t.name: t for t in (consultar_pedido, buscar_politicas, abrir_ticket)}
