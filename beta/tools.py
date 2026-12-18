# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Tools do Beta.

Mudanças em relação ao Alfa:
- consultar_pedido lê do SQLite (dado real, não dicionário).
- buscar_politicas usa RAG e devolve a FONTE de cada trecho (rastreabilidade).
- abrir_ticket VALIDA o pedido antes de agir (guardrail na própria tool) e é
  marcada como sensível em config.SENSITIVE_TOOLS -> passa por aprovação humana.

Regra de ouro: não confie só no prompt para regras de negócio. O prompt
"pede" ao LLM; a validação no código GARANTE.
"""

from langchain.tools import tool

from beta import db, rag


def _normalizar(pedido_id: str) -> str:
    return pedido_id.strip().lstrip("#")


@tool
def consultar_pedido(pedido_id: str) -> str:
    """Consulta status, itens, valor e previsão de entrega de um pedido pelo número (ex.: "1002")."""
    pedido = db.get_pedido(_normalizar(pedido_id))
    if pedido is None:
        return f"Pedido {pedido_id} não encontrado. Peça ao cliente para conferir o número."
    return str(pedido)


@tool
def buscar_politicas(pergunta: str) -> str:
    """Busca nas políticas da loja: entrega, frete, trocas, reembolso, pagamento e garantia."""
    docs = rag.search(pergunta)
    if not docs:
        return "Nenhuma política relevante encontrada."
    return "\n\n".join(f"[{d.metadata['fonte']}] {d.page_content}" for d in docs)


@tool
def abrir_ticket(pedido_id: str, motivo: str) -> str:
    """Abre chamado para a equipe humana quando o problema exige ação manual (defeito, atraso, extravio, cobrança)."""
    pedido_id = _normalizar(pedido_id)
    if db.get_pedido(pedido_id) is None:
        # Guardrail determinístico: corrige o bug do Alfa (ticket para pedido inexistente).
        return f"Erro: pedido {pedido_id} não existe. Ticket NÃO foi aberto."
    ticket_id = db.criar_ticket(pedido_id, motivo)
    return f"Ticket TCK-{ticket_id:04d} aberto para o pedido {pedido_id}. Prazo de resposta: 24h."


TOOLS = [consultar_pedido, buscar_politicas, abrir_ticket]
