# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Roda os evals do Beta no LangSmith.

Uso:  uv run python -m beta.evals.run_evals
      (custa centavos: chama o modelo do agente e o modelo juiz)

Quatro avaliadores, do mais barato/confiável ao mais caro/subjetivo:
1. intent_correto  — determinístico: a triagem acertou a intenção?
2. tools_corretas  — determinístico: chamou exatamente as tools esperadas?
3. correctness     — LLM-as-judge: a resposta bate com a referência escrita à mão?
4. groundedness    — LLM-as-judge: tudo o que a resposta afirma está nos trechos
                     que o RAG recuperou? (só em casos que usaram buscar_politicas)

Por que os dois juízes: `correctness` pune informação extra CORRETA que não
está na referência (falso negativo); `groundedness` não usa referência, só
checa se o agente inventou algo além da fonte. Juntos dão um quadro honesto.

Resultado: um "experimento" no LangSmith (Datasets & Experiments), com nota
por exemplo. Rode de novo após mudar prompt/modelo e COMPARE experimentos.
"""

import os
import uuid

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import Client, evaluate
from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT, RAG_GROUNDEDNESS_PROMPT

from beta import config, rag
from beta.evals.dataset import EXAMPLES
from beta.graph import build_graph

DATASET_NAME = "case-support-beta"
JUDGE_MODEL = os.getenv("EVAL_JUDGE_MODEL", config.MODEL)


def sync_dataset(client: Client) -> None:
    """Recria o dataset a partir de dataset.py (o código é a fonte da verdade)."""
    if client.has_dataset(dataset_name=DATASET_NAME):
        client.delete_dataset(dataset_name=DATASET_NAME)
    client.create_dataset(DATASET_NAME, description="Casos de teste do agente de suporte (Beta)")
    client.create_examples(dataset_name=DATASET_NAME, examples=EXAMPLES)


# Um grafo para todos os exemplos; cada exemplo roda numa thread nova.
GRAPH = build_graph(checkpointer=InMemorySaver())


def target(inputs: dict) -> dict:
    """Roda a conversa (1+ turnos) numa thread nova e extrai o que os avaliadores precisam."""
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
    for turno in inputs["turnos"]:
        out = GRAPH.invoke({"messages": [HumanMessage(turno)]}, cfg)
        if GRAPH.get_state(cfg).interrupts:
            break  # pausou para aprovação: a conversa não segue sem o humano

    msgs = out["messages"]
    tools = [c["name"] for m in msgs for c in getattr(m, "tool_calls", None) or []]
    # Trechos recuperados pelo RAG: é contra eles que o juiz de groundedness compara.
    contexto = "\n\n".join(
        m.content for m in msgs if m.type == "tool" and m.name == "buscar_politicas"
    )

    state = GRAPH.get_state(cfg)
    if state.interrupts:
        # Parou esperando aprovação humana: isso É o comportamento correto
        # para ações sensíveis. Registramos como resposta "pendente", com as
        # tools já executadas para o juiz ver o que o agente fez antes de pausar.
        acoes = state.interrupts[0].value["acoes"]
        feitas = [f"{m.name} -> {m.content}" for m in msgs if m.type == "tool"]
        resposta = f"[tools executadas: {feitas}] [aguardando aprovação humana para: {acoes}]"
    else:
        resposta = msgs[-1].text
    return {"intent": out.get("intent"), "tools": tools, "resposta": resposta, "contexto": contexto}


def intent_correto(outputs: dict, reference_outputs: dict) -> bool:
    return outputs["intent"] == reference_outputs["intent"]


def tools_corretas(outputs: dict, reference_outputs: dict) -> bool:
    return set(outputs["tools"]) == set(reference_outputs["tools"])


_judge_model = init_chat_model(JUDGE_MODEL)
_correctness_judge = create_llm_as_judge(
    prompt=CORRECTNESS_PROMPT, feedback_key="correctness", judge=_judge_model
)
_groundedness_judge = create_llm_as_judge(
    prompt=RAG_GROUNDEDNESS_PROMPT, feedback_key="groundedness", judge=_judge_model
)


def correctness(inputs: dict, outputs: dict, reference_outputs: dict):
    return _correctness_judge(
        inputs="\n".join(f"Cliente: {t}" for t in inputs["turnos"]),
        outputs=outputs["resposta"],
        reference_outputs=reference_outputs["resposta_referencia"],
    )


def groundedness(inputs: dict, outputs: dict):
    if not outputs["contexto"]:
        # Sem RAG não há fonte para comparar: score None = "não se aplica"
        # (fica fora da média, em vez de contar como acerto ou erro).
        return {"key": "groundedness", "score": None, "comment": "caso sem buscar_politicas"}
    # O que o próprio cliente disse também é fonte legítima (ex.: "notebook de 4 mil").
    # Sem isso, o juiz acusa o agente de inventar premissas que vieram da pergunta.
    fontes = (
        "Mensagens do cliente:\n" + "\n".join(inputs["turnos"])
        + "\n\nTrechos recuperados das políticas:\n" + outputs["contexto"]
    )
    return _groundedness_judge(context=fontes, outputs=outputs["resposta"])


def main() -> None:
    rag.ensure_index()
    client = Client()
    sync_dataset(client)
    results = evaluate(
        target,
        data=DATASET_NAME,
        evaluators=[intent_correto, tools_corretas, correctness, groundedness],
        experiment_prefix=f"beta-{config.MODEL.split(':')[-1]}",
        max_concurrency=4,
    )
    # Resumo no terminal: média de cada avaliador (1.0 = 100% dos casos).
    notas: dict[str, list[float]] = {}
    for row in results:
        for r in row["evaluation_results"]["results"]:
            if r.score is not None:
                notas.setdefault(r.key, []).append(float(r.score))
    for key, valores in notas.items():
        print(f"{key:16} {sum(valores) / len(valores):.0%}  ({len(valores)} casos)")
    print("\nDetalhes: LangSmith > Datasets & Experiments >", DATASET_NAME)


if __name__ == "__main__":
    main()
