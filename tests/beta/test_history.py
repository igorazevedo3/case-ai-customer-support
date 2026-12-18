# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Gestão de contexto: o que vai para o LLM é limitado e sempre válido."""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from beta.graph import build_graph, recent_history

from .conftest import FakeAgent, FakeTriage


def _conversa_longa(turnos: int):
    msgs = []
    for i in range(turnos):
        msgs += [
            HumanMessage(f"pergunta {i} " + "x" * 400),
            AIMessage("", tool_calls=[{"name": "consultar_pedido", "args": {"pedido_id": "1002"}, "id": f"c{i}"}]),
            ToolMessage("resultado " + "y" * 400, tool_call_id=f"c{i}", name="consultar_pedido"),
            AIMessage(f"resposta {i}"),
        ]
    return msgs


def test_recorte_respeita_orcamento_e_comeca_no_cliente():
    msgs = _conversa_longa(20)
    recorte = recent_history(msgs, max_tokens=1000)
    assert 0 < len(recorte) < len(msgs)
    assert recorte[0].type == "human"  # nunca começa com ToolMessage órfão
    assert recorte[-1] is msgs[-1]  # mantém o mais recente


def test_agente_recebe_historico_cortado_mas_state_guarda_tudo():
    agent = FakeAgent(AIMessage("ok"))
    graph = build_graph(checkpointer=InMemorySaver(), triage_model=FakeTriage("pedido"), agent_model=agent)
    cfg = {"configurable": {"thread_id": "longa"}}
    graph.update_state(cfg, {"messages": _conversa_longa(30)})

    graph.invoke({"messages": [HumanMessage("e agora?")]}, cfg)

    enviado = agent.chamadas[0]  # [SystemMessage, *histórico recortado]
    assert enviado[1].type == "human"
    assert len(enviado) < 30 * 4
    assert len(graph.get_state(cfg).values["messages"]) == 30 * 4 + 2  # nada foi apagado
