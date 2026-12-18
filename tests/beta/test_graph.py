# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Testes do fluxo do grafo: roteamento, tools e human-in-the-loop."""

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from beta import db
from beta.config import OUT_OF_SCOPE_REPLY
from beta.graph import build_graph

from .conftest import FakeAgent, FakeTriage, tool_call

CFG = {"configurable": {"thread_id": "t1"}}


def _graph(intent, *respostas):
    agent = FakeAgent(*respostas)
    graph = build_graph(
        checkpointer=InMemorySaver(), triage_model=FakeTriage(intent), agent_model=agent
    )
    return graph, agent


def _user(texto):
    return {"messages": [{"role": "user", "content": texto}]}


def test_fora_do_escopo_recusa_sem_chamar_agente():
    graph, agent = _graph("fora_escopo")
    out = graph.invoke(_user("Qual a capital da França?"), CFG)
    assert out["messages"][-1].content == OUT_OF_SCOPE_REPLY
    assert agent.chamadas == []  # o agente (caro) nem foi acionado


def test_tool_comum_roda_sem_aprovacao():
    graph, _ = _graph(
        "pedido",
        tool_call("consultar_pedido", {"pedido_id": "1002"}),
        AIMessage("Seu pedido está em transporte."),
    )
    out = graph.invoke(_user("status do 1002?"), CFG)
    assert out["intent"] == "pedido"
    assert "Bruno Lima" in out["messages"][-2].content  # ToolMessage
    assert out["messages"][-1].content == "Seu pedido está em transporte."


def test_ticket_pausa_para_aprovacao_e_executa_se_aprovado():
    graph, _ = _graph(
        "reclamacao",
        tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}),
        AIMessage("Ticket aberto."),
    )
    graph.invoke(_user("meu pedido 1004 atrasou"), CFG)

    state = graph.get_state(CFG)
    assert state.interrupts, "deveria pausar antes de abrir o ticket"
    assert db.listar_tickets() == []  # nada executado ainda

    out = graph.invoke(Command(resume={"decisao": "aprovar"}), CFG)
    assert len(db.listar_tickets()) == 1
    assert out["messages"][-1].content == "Ticket aberto."


def test_ticket_rejeitado_nao_executa_e_informa_agente():
    graph, agent = _graph(
        "reclamacao",
        tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}),
        AIMessage("Entendido, não abri o chamado."),
    )
    graph.invoke(_user("meu pedido 1004 atrasou"), CFG)
    graph.invoke(Command(resume={"decisao": "rejeitar", "motivo": "já resolvido"}), CFG)

    assert db.listar_tickets() == []
    ultima_entrada_do_agente = agent.chamadas[-1][-1]
    assert ultima_entrada_do_agente.type == "tool"
    assert "rejeitada" in ultima_entrada_do_agente.content


def test_ticket_editado_executa_com_args_corrigidos():
    graph, _ = _graph(
        "reclamacao",
        tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}),
        AIMessage("Ticket aberto."),
    )
    graph.invoke(_user("meu pedido 1004 atrasou"), CFG)
    graph.invoke(Command(resume={"decisao": "editar", "args": {"motivo": "atraso > 7 dias, prioridade alta"}}), CFG)

    tickets = db.listar_tickets()
    assert len(tickets) == 1
    assert tickets[0]["motivo"] == "atraso > 7 dias, prioridade alta"
    assert tickets[0]["pedido_id"] == "1004"  # campo não editado é mantido
    # A AIMessage no histórico foi SUBSTITUÍDA (mesmo id), não duplicada:
    pedidos_de_tool = [m for m in graph.get_state(CFG).values["messages"] if getattr(m, "tool_calls", None)]
    assert len(pedidos_de_tool) == 1
    assert pedidos_de_tool[0].tool_calls[0]["args"]["motivo"] == "atraso > 7 dias, prioridade alta"


def test_decisao_invalida_nao_executa():
    """Fail closed: resposta malformada no resume equivale a rejeitar."""
    graph, agent = _graph(
        "reclamacao",
        tool_call("abrir_ticket", {"pedido_id": "1004", "motivo": "atraso"}),
        AIMessage("Não abri o chamado."),
    )
    graph.invoke(_user("meu pedido 1004 atrasou"), CFG)
    graph.invoke(Command(resume={"aprovado": True}), CFG)  # formato antigo/errado

    assert db.listar_tickets() == []
    assert "decisão inválida" in agent.chamadas[-1][-1].content
