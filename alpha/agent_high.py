# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Versão ALTO NÍVEL: o agente inteiro em uma chamada de `create_agent`.

`create_agent` (LangChain v1) monta por baixo um grafo LangGraph com o
loop ReAct pronto:

    ┌─────────┐   tem tool_calls?   ┌─────────┐
    │  model  │ ──────── sim ──────▶│  tools  │
    └─────────┘ ◀───────────────────└─────────┘
         │ não
         ▼
        FIM

Use esta versão no dia a dia. Leia `agent_graph.py` para ver o mesmo loop
montado à mão, peça por peça.
"""

from langchain.agents import create_agent

from alpha.config import MODEL, SYSTEM_PROMPT
from alpha.tools import TOOLS


def build_agent(checkpointer=None):
    """Cria o agente.

    `checkpointer` é o que dá MEMÓRIA entre turnos: ele salva o state
    (lista de mensagens) a cada passo, indexado por `thread_id`.
    - No chat do terminal passamos um InMemorySaver.
    - No LangGraph Studio passamos None, porque o próprio servidor
      já injeta a persistência dele.
    """
    return create_agent(
        model=MODEL,  # string "openai:gpt-6-luna" -> o LangChain resolve o provedor
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=checkpointer,
        name="suporte_alpha_high",
    )


# Variável que o LangGraph Studio carrega (ver langgraph.json na raiz).
graph = build_agent()
