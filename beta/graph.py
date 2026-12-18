# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Grafo do Beta: triagem -> agente -> (aprovação humana) -> tools.

              ┌──────────┐  fora_escopo   ┌─────────┐
  START ────▶ │  triage  │ ─────────────▶ │ recusar │ ──▶ END
              └──────────┘                └─────────┘
                   │ demais intenções
                   ▼
              ┌──────────┐  sem tool_calls ──▶ END
              │  agent   │ ◀─────────────────────────┐
              └──────────┘                           │
                   │ tool_calls                      │
          sensível?├── sim ──▶ ┌───────────┐ rejeitou │
                   │           │ aprovacao │ ─────────┤
                   │ não       └───────────┘          │
                   ▼                 │ aprovou        │
              ┌──────────┐ ◀─────────┘                │
              │  tools   │ ───────────────────────────┘
              └──────────┘

Três padrões de mercado aparecem aqui:
1. ROUTER/GUARDRAIL: um LLM barato classifica antes do agente principal.
2. HUMAN-IN-THE-LOOP: `interrupt()` PAUSA o grafo, salva o state no
   checkpointer e espera uma decisão externa (pode levar horas).
3. INJEÇÃO DE DEPENDÊNCIA: os modelos entram como parâmetro de build_graph,
   o que permite testar o grafo com modelos falsos (sem custo, determinístico).
"""

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage, trim_messages
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from beta.config import (
    AGENT_MAX_TOKENS,
    AGENT_PROMPT,
    MODEL,
    OUT_OF_SCOPE_REPLY,
    SENSITIVE_TOOLS,
    TRIAGE_MAX_TOKENS,
    TRIAGE_PROMPT,
)
from beta.state import SupportState, Triage
from beta.tools import TOOLS


def recent_history(messages: list[BaseMessage], max_tokens: int) -> list[BaseMessage]:
    """GESTÃO DE CONTEXTO: mantém só as mensagens mais recentes que cabem no orçamento.

    `start_on="human"` garante que o recorte comece numa mensagem do cliente.
    Isso evita mandar um ToolMessage "órfão" (sem a AIMessage que pediu a tool),
    que a API da OpenAI rejeita com erro. Cortar com `messages[-N:]` não garante isso.
    """
    return trim_messages(
        messages,
        max_tokens=max_tokens,
        token_counter="approximate",  # estimativa por caracteres, sem tokenizer
        strategy="last",
        start_on="human",
    )


def build_graph(checkpointer=None, triage_model=None, agent_model=None):
    """Monta o grafo.

    triage_model: runnable que recebe mensagens e devolve um `Triage`.
    agent_model:  chat model já com as tools anexadas (bind_tools).
    Ambos opcionais: por padrão usam o MODEL do config.
    """
    if triage_model is None or agent_model is None:
        llm = init_chat_model(MODEL)
        triage_model = triage_model or llm.with_structured_output(Triage)
        agent_model = agent_model or llm.bind_tools(TOOLS)

    # ---------- Nodes ----------

    def triage(state: SupportState) -> dict:
        """Classifica a intenção. Structured output -> objeto Triage validado."""
        recentes = recent_history(state["messages"], TRIAGE_MAX_TOKENS)
        result: Triage = triage_model.invoke([SystemMessage(TRIAGE_PROMPT), *recentes])
        return {"intent": result.intent}

    def recusar(state: SupportState) -> dict:
        """Resposta fixa para fora do escopo: zero tokens, zero risco de alucinação."""
        return {"messages": [AIMessage(OUT_OF_SCOPE_REPLY)]}

    def agent(state: SupportState) -> dict:
        historico = recent_history(state["messages"], AGENT_MAX_TOKENS)
        response = agent_model.invoke([SystemMessage(AGENT_PROMPT), *historico])
        return {"messages": [response]}

    def aprovacao(state: SupportState) -> Command:
        """HUMAN-IN-THE-LOOP.

        Na 1ª execução, `interrupt()` pausa o grafo e devolve o payload para
        quem chamou (CLI, Studio, API). Quando alguém retoma com
        `Command(resume=...)`, este node RODA DE NOVO desde o início e, dessa
        vez, `interrupt()` retorna o valor enviado no resume.
        """
        ai_msg = state["messages"][-1]
        resposta = interrupt(
            {
                "pergunta": "Aprovar, editar ou rejeitar a(s) ação(ões) abaixo?",
                "acoes": [{"tool": c["name"], "args": c["args"]} for c in ai_msg.tool_calls],
                "formato_resposta": {
                    "decisao": "aprovar | editar | rejeitar",
                    "args": "(só para editar) campos a alterar, ex.: {'motivo': '...'}",
                    "motivo": "(só para rejeitar) por que foi rejeitado",
                },
            }
        )
        decisao = resposta.get("decisao")

        if decisao == "aprovar":
            return Command(goto="tools")

        if decisao == "editar":
            # O humano corrige os argumentos ANTES de executar. Substituímos a
            # AIMessage original por uma cópia com os args editados: o reducer
            # de mensagens troca pelo MESMO id (em vez de anexar uma nova).
            novos_args = resposta.get("args") or {}
            tool_calls = [
                {**c, "args": {**c["args"], **novos_args}} if c["name"] in SENSITIVE_TOOLS else c
                for c in ai_msg.tool_calls
            ]
            editada = ai_msg.model_copy(update={"tool_calls": tool_calls})
            return Command(goto="tools", update={"messages": [editada]})

        # Rejeitado (ou decisão desconhecida: na dúvida, NÃO executa — "fail closed").
        # O LLM precisa de uma ToolMessage para CADA tool_call (exigência da API).
        motivo = resposta.get("motivo") or (
            "sem motivo informado" if decisao == "rejeitar" else f"decisão inválida: {decisao!r}"
        )
        rejeicoes = [
            ToolMessage(
                content=f"Ação rejeitada pelo atendente humano: {motivo}",
                tool_call_id=c["id"],
                name=c["name"],
            )
            for c in ai_msg.tool_calls
        ]
        return Command(goto="agent", update={"messages": rejeicoes})

    # ---------- Roteadores (edges condicionais) ----------

    def route_after_triage(state: SupportState) -> str:
        return "recusar" if state["intent"] == "fora_escopo" else "agent"

    def route_after_agent(state: SupportState) -> str:
        tool_calls = getattr(state["messages"][-1], "tool_calls", None)
        if not tool_calls:
            return END
        if any(c["name"] in SENSITIVE_TOOLS for c in tool_calls):
            return "aprovacao"
        return "tools"

    # ---------- Montagem ----------

    builder = StateGraph(SupportState)
    builder.add_node("triage", triage)
    builder.add_node("recusar", recusar)
    builder.add_node("agent", agent)
    # `destinations` só informa o desenho do grafo: aprovacao decide o próximo
    # passo via Command(goto=...), não por edge fixa.
    builder.add_node("aprovacao", aprovacao, destinations=("tools", "agent"))
    builder.add_node("tools", ToolNode(TOOLS))

    builder.add_edge(START, "triage")
    builder.add_conditional_edges("triage", route_after_triage, ["recusar", "agent"])
    builder.add_edge("recusar", END)
    builder.add_conditional_edges("agent", route_after_agent, ["aprovacao", "tools", END])
    builder.add_edge("tools", "agent")

    return builder.compile(checkpointer=checkpointer, name="suporte_beta")


# Para o LangGraph Studio (ver langgraph.json). O servidor injeta a persistência.
graph = build_graph()
