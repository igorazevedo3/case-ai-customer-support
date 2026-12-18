# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Chat no terminal do Beta, com aprovação humana e memória persistente.

Uso (na raiz do projeto):
    uv run python -m beta.chat                  # nova conversa
    uv run python -m beta.chat --thread <id>    # retoma uma conversa anterior

Comandos: "sair" encerra; "tickets" lista tickets abertos.

Neste CLI você faz DOIS papéis: o cliente e o atendente humano que aprova
ações sensíveis. Num produto real, a aprovação iria para outra tela/pessoa.
"""

import argparse
import uuid

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from beta import config, db, rag
from beta.graph import build_graph


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--thread", help="thread_id de uma conversa para retomar")
    args = parser.parse_args()

    rag.ensure_index()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    # MEMÓRIA PERSISTENTE: o state de cada passo vai para um arquivo SQLite.
    # Feche o programa, abra com --thread <id> e a conversa continua.
    with SqliteSaver.from_conn_string(str(config.CHECKPOINT_PATH)) as checkpointer:
        graph = build_graph(checkpointer=checkpointer)
        thread_id = args.thread or str(uuid.uuid4())
        cfg = {"configurable": {"thread_id": thread_id}}

        historico = graph.get_state(cfg).values.get("messages", [])
        print(f"Suporte Lojinha Pixel (Beta) — thread {thread_id}")
        if historico:
            print(f"(conversa retomada: {len(historico)} mensagens no histórico)")
        print('Comandos: "sair", "tickets".\n')

        while True:
            user_input = input("Você: ").strip()
            if not user_input:
                continue
            if user_input.lower() == "sair":
                print(f"\nPara retomar: uv run python -m beta.chat --thread {thread_id}")
                break
            if user_input.lower() == "tickets":
                for t in db.listar_tickets():
                    print(f"  TCK-{t['id']:04d} | pedido {t['pedido_id']} | {t['motivo']}")
                continue

            payload = {"messages": [{"role": "user", "content": user_input}]}
            # Loop: roda o grafo; se ele pausar num interrupt, pergunta ao
            # "atendente" e retoma com Command(resume=...) até terminar.
            while payload is not None:
                _run(graph, payload, cfg)
                payload = _handle_interrupt(graph, cfg)
            print()


def _run(graph, payload, cfg) -> None:
    for update in graph.stream(payload, cfg, stream_mode="updates"):
        for node, output in update.items():
            if node == "__interrupt__" or not output:
                continue
            if "intent" in output:
                print(f"  [triage] intenção: {output['intent']}")
            for msg in output.get("messages", []):
                if getattr(msg, "tool_calls", None):
                    for c in msg.tool_calls:
                        print(f"  [{node}] quer chamar {c['name']}({c['args']})")
                elif msg.type == "tool":
                    print(f"  [{node}] {msg.name}: {str(msg.content).replace(chr(10), ' ')[:110]}")
                elif msg.text:
                    print(f"Agente: {msg.text}")


def _handle_interrupt(graph, cfg):
    """Se o grafo está pausado, coleta a decisão humana e devolve o Command de resume."""
    state = graph.get_state(cfg)
    if not state.interrupts:
        return None
    pedido = state.interrupts[0].value
    print("\n  ⏸  APROVAÇÃO NECESSÁRIA (papel: atendente humano)")
    for acao in pedido["acoes"]:
        print(f"     {acao['tool']}({acao['args']})")
    escolha = input("     [a]provar, [e]ditar ou [r]ejeitar? ").strip().lower()[:1]

    if escolha == "a":
        return Command(resume={"decisao": "aprovar"})
    if escolha == "e":
        # Edita campo a campo; Enter mantém o valor sugerido pelo agente.
        novos_args = {}
        for nome, valor in pedido["acoes"][0]["args"].items():
            novo = input(f"     {nome} [{valor}]: ").strip()
            if novo:
                novos_args[nome] = novo
        return Command(resume={"decisao": "editar", "args": novos_args})
    motivo = input("     Motivo da rejeição: ").strip()
    return Command(resume={"decisao": "rejeitar", "motivo": motivo})


if __name__ == "__main__":
    main()
