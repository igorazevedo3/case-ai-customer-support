# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Grafo principal do Estável: guardrail -> router -> especialista.

                 ┌───────────┐ injection  ┌──────────┐
   START ──────▶ │ guardrail │ ─────────▶ │ bloquear │ ─▶ END
                 └───────────┘            └──────────┘
                       │ (PII mascarado)
                       ▼
                 ┌───────────┐ fora_escopo ─▶ recusar ─▶ END
                 │  router   │ saudacao    ─▶ saudar  ─▶ END
                 └───────────┘
             pedido │   politica │   reclamacao │
                    ▼            ▼              ▼
              [pedidos]    [politicas]    [reclamacoes]   ← subgrafos (especialistas)
                    └────────────┴──────────────┴──▶ END

Respostas fixas (bloquear/recusar/saudar) não chamam LLM: custo zero,
latência mínima e nenhum risco de o modelo "improvisar".
"""

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph

from beta.state import Intent, Triage
from stable.agents.prompts import (
    BLOCKED_REPLY,
    GREETING_REPLY,
    PEDIDOS_PROMPT,
    POLITICAS_PROMPT,
    RECLAMACOES_PROMPT,
    ROUTER_PROMPT,
)
from stable.agents.specialist import build_specialist, recent_history
from stable.config import MODEL, ROUTER_MAX_TOKENS
from stable.guardrails import looks_like_injection, mask_pii

# Qual especialista atende cada intenção, e quais tools ele recebe.
SPECIALISTS = {
    "pedidos": (PEDIDOS_PROMPT, ["consultar_pedido"]),
    "politicas": (POLITICAS_PROMPT, ["buscar_politicas"]),
    # Reclamações também consultam políticas: o router às vezes classifica dúvidas
    # como "posso trocar com defeito?" como reclamação. Sem essa tool, o especialista
    # não conseguia responder (regressão detectada pelos evals vs. o Beta).
    "reclamacoes": (RECLAMACOES_PROMPT, ["consultar_pedido", "abrir_ticket", "buscar_politicas"]),
}
INTENT_TO_NODE = {
    "pedido": "pedidos",
    "politica": "politicas",
    "reclamacao": "reclamacoes",
    "saudacao": "saudar",
    "fora_escopo": "recusar",
}


class StableState(MessagesState):
    intent: Intent | None
    pii: list[str]  # tipos de dado pessoal mascarados no último turno (para auditoria)


def build_graph(
    tools: dict,
    checkpointer=None,
    router_model=None,
    agent_models: dict | None = None,
    criar_llm=lambda: init_chat_model(MODEL),
):
    """Monta o grafo completo.

    tools: dict nome -> tool, vindo de stable.tools.make_tools(store, vectorstore, dono).
    router_model / agent_models: injetáveis para testes; por padrão usam MODEL.
    criar_llm: de onde vem o modelo, para usar a chave de quem está pedindo.
    """
    agent_models = dict(agent_models or {})
    if router_model is None or len(agent_models) < len(SPECIALISTS):
        llm = criar_llm()
        router_model = router_model or llm.with_structured_output(Triage)
        for name, (_, tool_names) in SPECIALISTS.items():
            agent_models.setdefault(name, llm.bind_tools([tools[t] for t in tool_names]))

    def guardrail(state: StableState) -> dict:
        """Mascara PII da última mensagem do cliente e marca injection óbvia."""
        ultima = state["messages"][-1]
        texto = ultima.text if isinstance(ultima, HumanMessage) else ""
        mascarado, pii = mask_pii(texto)
        update: dict = {"pii": pii, "intent": None}
        if mascarado != texto:
            # Mesmo id => o reducer SUBSTITUI a mensagem: o texto original com
            # dados pessoais não chega ao LLM nem fica salvo no checkpoint.
            update["messages"] = [HumanMessage(mascarado, id=ultima.id)]
        if looks_like_injection(texto):
            update["intent"] = "fora_escopo"
        return update

    def route_after_guardrail(state: StableState) -> str:
        return "bloquear" if state["intent"] == "fora_escopo" else "router"

    def router(state: StableState) -> dict:
        recentes = recent_history(state["messages"], ROUTER_MAX_TOKENS)
        result: Triage = router_model.invoke([SystemMessage(ROUTER_PROMPT), *recentes])
        return {"intent": result.intent}

    def route_after_router(state: StableState) -> str:
        return INTENT_TO_NODE[state["intent"]]

    builder = StateGraph(StableState)
    builder.add_node("guardrail", guardrail)
    builder.add_node("router", router)
    builder.add_node("bloquear", lambda s: {"messages": [AIMessage(BLOCKED_REPLY)]})
    builder.add_node("recusar", lambda s: {"messages": [AIMessage(BLOCKED_REPLY)]})
    builder.add_node("saudar", lambda s: {"messages": [AIMessage(GREETING_REPLY)]})
    for name, (prompt, tool_names) in SPECIALISTS.items():
        subgraph = build_specialist(name, prompt, [tools[t] for t in tool_names], agent_models[name])
        builder.add_node(name, subgraph)

    builder.add_edge(START, "guardrail")
    builder.add_conditional_edges("guardrail", route_after_guardrail, ["bloquear", "router"])
    builder.add_conditional_edges("router", route_after_router, list(INTENT_TO_NODE.values()))
    for node in ["bloquear", "recusar", "saudar", *SPECIALISTS]:
        builder.add_edge(node, END)

    return builder.compile(checkpointer=checkpointer, name="suporte_stable")
