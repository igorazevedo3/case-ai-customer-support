# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Chat no terminal com o agente de suporte.

Uso (na raiz do projeto):
    uv run python -m alpha.chat            # versão alto nível (create_agent)
    uv run python -m alpha.chat --graph    # versão baixo nível (StateGraph)

Comandos no chat: "sair" encerra; "nova" inicia uma conversa nova (novo thread_id).
"""

import sys
import uuid

from langgraph.checkpoint.memory import InMemorySaver


def main() -> None:
    if "--graph" in sys.argv:
        from alpha.agent_graph import build_agent
        modo = "baixo nível (StateGraph)"
    else:
        from alpha.agent_high import build_agent
        modo = "alto nível (create_agent)"

    # MEMÓRIA CURTA: o checkpointer guarda o histórico de cada conversa.
    # InMemorySaver = RAM (some ao fechar). No Beta trocamos por SQLite/Postgres.
    agent = build_agent(checkpointer=InMemorySaver())

    # thread_id identifica UMA conversa. Mesmo thread_id = agente lembra do que
    # foi dito antes. Num produto real, seria o id da sessão do cliente.
    thread_id = str(uuid.uuid4())

    print(f"Suporte Lojinha Pixel — modo {modo}")
    print('Digite "sair" para encerrar ou "nova" para nova conversa.\n')

    while True:
        user_input = input("Você: ").strip()
        if not user_input:
            continue
        if user_input.lower() == "sair":
            break
        if user_input.lower() == "nova":
            thread_id = str(uuid.uuid4())
            print("(nova conversa)\n")
            continue

        config = {"configurable": {"thread_id": thread_id}}

        # stream_mode="updates" emite um evento a cada node executado.
        # Assim você VÊ o loop ReAct acontecendo: modelo -> tool -> modelo.
        for update in agent.stream(
            {"messages": [{"role": "user", "content": user_input}]},
            config=config,
            stream_mode="updates",
        ):
            for node_name, node_output in update.items():
                if not node_output or "messages" not in node_output:
                    continue
                for msg in node_output["messages"]:
                    _print_step(node_name, msg)
        print()


def _print_step(node_name: str, msg) -> None:
    """Imprime cada passo do agente de forma didática."""
    tool_calls = getattr(msg, "tool_calls", None)
    if tool_calls:
        for call in tool_calls:
            print(f"  [{node_name}] decidiu chamar {call['name']}({call['args']})")
    elif msg.type == "tool":
        preview = str(msg.content).replace("\n", " ")[:120]
        print(f"  [{node_name}] {msg.name} retornou: {preview}")
    elif msg.text:
        # .text junta só os blocos de texto. Modelos de raciocínio devolvem
        # `content` como LISTA de blocos (ex.: reasoning + text), não string.
        print(f"Agente: {msg.text}")


if __name__ == "__main__":
    main()
