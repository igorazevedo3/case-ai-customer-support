# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Tools: as "mãos" do agente.

CONCEITO-CHAVE: o LLM não executa código. Ele só "pede" para chamar uma tool,
devolvendo um JSON tipo {"name": "consultar_pedido", "args": {"pedido_id": "1002"}}.
Quem executa de verdade é o nosso código (o ToolNode), que devolve o resultado
ao LLM como uma ToolMessage.

O decorator @tool transforma uma função Python comum em uma tool:
- o NOME da função vira o nome da tool;
- a DOCSTRING vira a descrição que o LLM lê para decidir quando usá-la;
- os TYPE HINTS viram o schema (JSON Schema) dos argumentos.

Ou seja: docstring e nomes de parâmetros são prompt. Escreva-os com cuidado.
"""

import re

from langchain.tools import tool

from alpha.data import FAQ, PEDIDOS, TICKETS


@tool
def consultar_pedido(pedido_id: str) -> str:
    """Consulta status, itens, valor e previsão de entrega de um pedido pelo número (ex.: "1002")."""
    pedido = PEDIDOS.get(pedido_id.strip().lstrip("#"))
    if pedido is None:
        # Retornar um erro legível (em vez de lançar exceção) deixa o LLM
        # se recuperar sozinho, ex.: pedindo ao cliente para conferir o número.
        return f"Pedido {pedido_id} não encontrado."
    return str(pedido)


@tool
def buscar_faq(pergunta: str) -> str:
    """Busca respostas na FAQ da loja sobre prazos, trocas, reembolso, pagamento e garantia."""
    palavras = set(re.findall(r"\w+", pergunta.lower()))  # ignora pontuação
    # Ranking ingênuo: conta quantas palavras-chave aparecem na pergunta.
    pontuados = [
        (len(palavras & set(item["palavras_chave"])), item) for item in FAQ
    ]
    relevantes = [item for score, item in sorted(pontuados, key=lambda x: -x[0]) if score > 0]
    if not relevantes:
        return "Nenhuma resposta encontrada na FAQ."
    return "\n".join(f"P: {i['pergunta']}\nR: {i['resposta']}" for i in relevantes[:2])


@tool
def abrir_ticket(pedido_id: str, motivo: str) -> str:
    """Abre um ticket para a equipe humana quando o problema não pode ser resolvido pelo assistente."""
    # ATENÇÃO: esta tool tem EFEITO COLATERAL (escreve algo no mundo).
    # No Beta vamos exigir aprovação humana antes de executá-la (human-in-the-loop).
    ticket_id = f"TCK-{len(TICKETS) + 1:04d}"
    TICKETS.append({"id": ticket_id, "pedido_id": pedido_id, "motivo": motivo})
    return f"Ticket {ticket_id} aberto para o pedido {pedido_id}. Prazo de resposta: 24h."


# Lista única exportada — os dois agentes usam exatamente as mesmas tools.
TOOLS = [consultar_pedido, buscar_faq, abrir_ticket]
