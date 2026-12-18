# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Versão BAIXO NÍVEL: o mesmo agente montado à mão com LangGraph.

Um agente LangGraph tem 4 ingredientes:

1. STATE  — a "memória de trabalho" que flui pelo grafo.
            Aqui é `MessagesState`: um dict com a chave "messages".
2. NODES  — funções que recebem o state e devolvem uma ATUALIZAÇÃO do state.
3. EDGES  — as setas: para qual node ir depois.
            Edge condicional = uma função decide o próximo node.
4. COMPILE — transforma a definição em algo executável (.invoke / .stream).

O resultado é funcionalmente equivalente ao `create_agent` de agent_high.py.
A vantagem de saber montar na mão: no Beta/Estável vamos inserir nodes
próprios (ex.: guardrail, aprovação humana, roteador) no meio deste fluxo.
"""

from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from alpha.config import MODEL, SYSTEM_PROMPT
from alpha.tools import TOOLS

# init_chat_model cria o cliente do LLM a partir de "provedor:modelo".
# bind_tools anexa o schema das tools em toda chamada: é assim que o LLM
# "fica sabendo" que elas existem e pode responder com tool_calls.
llm = init_chat_model(MODEL).bind_tools(TOOLS)


def call_model(state: MessagesState) -> dict:
    """NODE 'agent': chama o LLM com o histórico e devolve a resposta.

    O system prompt NÃO fica salvo no state; é colado na frente a cada chamada.
    A resposta pode ser (a) texto final para o cliente ou (b) um pedido de
    tool_calls.
    """
    messages = [SystemMessage(SYSTEM_PROMPT), *state["messages"]]
    response = llm.invoke(messages)
    # Devolvemos só a ATUALIZAÇÃO. O MessagesState usa um "reducer" que
    # ANEXA a nova mensagem à lista, em vez de sobrescrever.
    return {"messages": [response]}


def build_agent(checkpointer=None):
    builder = StateGraph(MessagesState)

    # --- Nodes ---
    builder.add_node("agent", call_model)
    # ToolNode: lê os tool_calls da última AIMessage, executa as funções
    # Python correspondentes e devolve ToolMessages com os resultados.
    builder.add_node("tools", ToolNode(TOOLS))

    # --- Edges ---
    builder.add_edge(START, "agent")
    # tools_condition olha a última mensagem:
    #   tem tool_calls  -> vai para "tools"
    #   não tem         -> vai para END (resposta final)
    builder.add_conditional_edges("agent", tools_condition)
    # Depois de executar as tools, SEMPRE volta para o LLM ler o resultado.
    # Esse ciclo agent -> tools -> agent é o famoso loop ReAct.
    builder.add_edge("tools", "agent")

    return builder.compile(checkpointer=checkpointer, name="suporte_alpha_graph")


# Variável que o LangGraph Studio carrega (ver langgraph.json na raiz).
graph = build_agent()
