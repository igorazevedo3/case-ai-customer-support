# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Fábrica de agentes especialistas.

Cada especialista é um SUBGRAFO completo (agente -> [aprovação] -> tools ->
agente), plugado como um único node no grafo principal. É o padrão
"multi-agente com router": o router decide QUEM atende; cada especialista
tem prompt e tools próprios e não enxerga as tools dos outros.

Isolar tools por agente é também segurança: o especialista de políticas
simplesmente NÃO TEM acesso a `abrir_ticket`.
"""

from langchain_core.messages import BaseMessage, SystemMessage, ToolMessage, trim_messages
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from stable.config import AGENT_MAX_TOKENS, SENSITIVE_TOOLS


def recent_history(messages: list[BaseMessage], max_tokens: int) -> list[BaseMessage]:
    """Recorte por orçamento, começando numa mensagem humana (sem ToolMessage órfão)."""
    return trim_messages(
        messages, max_tokens=max_tokens, token_counter="approximate",
        strategy="last", start_on="human",
    )


def build_specialist(name: str, prompt: str, tools: list[BaseTool], model):
    """Monta o subgrafo de um especialista.

    model: chat model JÁ com as tools anexadas (bind_tools) — ou um fake nos testes.
    """
    has_sensitive = any(t.name in SENSITIVE_TOOLS for t in tools)

    def agent(state: MessagesState) -> dict:
        historico = recent_history(state["messages"], AGENT_MAX_TOKENS)
        response = model.invoke([SystemMessage(prompt), *historico])
        return {"messages": [response]}

    def route(state: MessagesState) -> str:
        calls = getattr(state["messages"][-1], "tool_calls", None)
        if not calls:
            return END
        # Só vai para aprovação quem TEM tool sensível. Se o modelo "alucinar" uma
        # tool que não é dele, o ToolNode devolve erro ao modelo (sem executar nada).
        if has_sensitive and any(c["name"] in SENSITIVE_TOOLS for c in calls):
            return "aprovacao"
        return "tools"

    def aprovacao(state: MessagesState) -> Command:
        """Human-in-the-loop: aprovar, editar ou rejeitar (igual ao Beta)."""
        ai_msg = state["messages"][-1]
        resposta = interrupt(
            {
                "agente": name,
                "acoes": [{"tool": c["name"], "args": c["args"]} for c in ai_msg.tool_calls],
                "formato_resposta": {"decisao": "aprovar | editar | rejeitar", "args": {}, "motivo": ""},
            }
        )
        decisao = resposta.get("decisao") if isinstance(resposta, dict) else None
        if decisao == "aprovar":
            return Command(goto="tools")
        if decisao == "editar":
            novos = resposta.get("args") or {}
            calls = [
                {**c, "args": {**c["args"], **novos}} if c["name"] in SENSITIVE_TOOLS else c
                for c in ai_msg.tool_calls
            ]
            return Command(goto="tools", update={"messages": [ai_msg.model_copy(update={"tool_calls": calls})]})
        motivo = (resposta.get("motivo") if isinstance(resposta, dict) else None) or (
            "sem motivo informado" if decisao == "rejeitar" else f"decisão inválida: {decisao!r}"
        )
        rejeicoes = [
            ToolMessage(f"Ação rejeitada pelo atendente humano: {motivo}", tool_call_id=c["id"], name=c["name"])
            for c in ai_msg.tool_calls
        ]
        return Command(goto="agent", update={"messages": rejeicoes})

    builder = StateGraph(MessagesState)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(tools))
    destinos = ["tools", END]
    if has_sensitive:
        builder.add_node("aprovacao", aprovacao, destinations=("tools", "agent"))
        destinos.append("aprovacao")
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route, destinos)
    builder.add_edge("tools", "agent")
    return builder.compile(name=name)
