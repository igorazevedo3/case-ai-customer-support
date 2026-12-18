# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Evals do Estável: MESMO dataset e avaliadores do Beta, outro alvo.

Uso:  uv run python -m stable.evals.run_evals     (backend memory; custa centavos)

Reusar o dataset é o ponto: assim dá para comparar Beta x Estável lado a
lado no LangSmith e responder "a arquitetura nova piorou alguma coisa?".
"""

import uuid

from langchain_core.messages import HumanMessage
from langsmith import Client, evaluate

from beta.evals.dataset import EXAMPLES
from beta.evals.run_evals import correctness, groundedness, intent_correto, tools_corretas
from stable import config
from stable.runtime import memory_runtime

DATASET_NAME = "case-support-stable"


def make_target(graph):
    def target(inputs: dict) -> dict:
        cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
        for turno in inputs["turnos"]:
            out = graph.invoke({"messages": [HumanMessage(turno)]}, cfg)
            if graph.get_state(cfg).interrupts:
                break
        msgs = out["messages"]
        state = graph.get_state(cfg, subgraphs=True)
        if state.interrupts:
            # Pausa DENTRO de um subgrafo: as mensagens do especialista ainda estão
            # no estado do subgrafo (o pai só recebe quando o subgrafo termina).
            sub = next(t.state for t in state.tasks if t.state is not None)
            msgs = sub.values["messages"]
        tools = [c["name"] for m in msgs for c in getattr(m, "tool_calls", None) or []]
        contexto = "\n\n".join(m.content for m in msgs if m.type == "tool" and m.name == "buscar_politicas")
        if state.interrupts:
            acoes = state.interrupts[0].value["acoes"]
            feitas = [f"{m.name} -> {m.content}" for m in msgs if m.type == "tool"]
            resposta = f"[tools executadas: {feitas}] [aguardando aprovação humana para: {acoes}]"
        else:
            resposta = msgs[-1].text
        return {"intent": out.get("intent"), "tools": tools, "resposta": resposta, "contexto": contexto}

    return target


def main() -> None:
    client = Client()
    if client.has_dataset(dataset_name=DATASET_NAME):
        client.delete_dataset(dataset_name=DATASET_NAME)
    client.create_dataset(DATASET_NAME, description="Mesmo dataset do Beta, rodando no Estável")
    client.create_examples(dataset_name=DATASET_NAME, examples=EXAMPLES)

    with memory_runtime() as rt:
        results = evaluate(
            make_target(rt.graph),
            data=DATASET_NAME,
            evaluators=[intent_correto, tools_corretas, correctness, groundedness],
            experiment_prefix=f"stable-{config.MODEL.split(':')[-1]}",
            max_concurrency=4,
        )
    notas: dict[str, list[float]] = {}
    for row in results:
        for r in row["evaluation_results"]["results"]:
            if r.score is not None:
                notas.setdefault(r.key, []).append(float(r.score))
    for key, valores in notas.items():
        print(f"{key:16} {sum(valores) / len(valores):.0%}  ({len(valores)} casos)")


if __name__ == "__main__":
    main()
