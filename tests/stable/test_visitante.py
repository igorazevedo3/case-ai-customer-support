# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""A chave do visitante e o isolamento entre visitas, com o cliente real da OpenAI.

Cada teste roda em memória e, quando há banco (STABLE_PG_TESTS=1), também no Postgres.
"""

import json
import os
import threading

import pytest
from fastapi.testclient import TestClient

from stable import config, runtime
from stable.api import main
from tests.stable.openai_falsa import OpenAIFalsa

ANA = "sk-proj-ana-0123456789abcdef"
BIA = "sk-proj-bia-0123456789abcdef"
RUIM = "sk-proj-ruim-0123456789abcdef"
DO_SERVIDOR = "sk-proj-servidor-0123456789abcdef"
SEM_BANCO = pytest.mark.skipif(os.getenv("STABLE_PG_TESTS") != "1", reason="defina STABLE_PG_TESTS=1 e DATABASE_URL")


@pytest.fixture
def openai_falsa(monkeypatch):
    servidor = OpenAIFalsa()
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENAI_BASE_URL", servidor.url)
    monkeypatch.setenv("OPENAI_API_KEY", DO_SERVIDOR)
    yield servidor
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture(params=["memory", pytest.param("postgres", marks=SEM_BANCO)])
def api(request, openai_falsa, monkeypatch):
    """A API de pé. `api()` devolve um navegador novo, com os próprios cookies."""
    monkeypatch.setattr(config, "BACKEND", request.param)
    if request.param == "postgres":
        _no_banco("DROP SCHEMA IF EXISTS suporte CASCADE")
    with TestClient(main.app):
        yield lambda: TestClient(main.app)


def _no_banco(comando: str) -> list[tuple]:
    import psycopg

    with psycopg.connect(config.DATABASE_URL, autocommit=True) as conexao:
        cursor = conexao.execute(comando)
        return cursor.fetchall() if cursor.description else []


def _tudo_que_foi_salvo() -> str:
    """O conteúdo de todas as tabelas, com os bytes lidos como texto."""
    if config.BACKEND == "memory":
        rt = main.app.state.runtime
        cp = rt.checkpointer
        return repr((cp.storage, cp.writes, cp.blobs, rt.store._tickets, rt.store._conversas))
    tabelas = [t for (t,) in _no_banco("SELECT tablename FROM pg_tables WHERE schemaname = 'suporte'")]
    assert "checkpoint_writes" in tabelas
    return repr([_no_banco(f"SELECT * FROM suporte.{t}") for t in tabelas])


def enviar(navegador, texto, chave=ANA, thread_id=None, caminho="/chat", **corpo):
    corpo = corpo or {"message": texto, "thread_id": thread_id}
    res = navegador.post(caminho, json=corpo, headers={"X-OpenAI-Key": chave})
    if res.status_code != 200:
        return [{"type": "http", "status": res.status_code, **res.json()["detail"]}]
    return [json.loads(x[6:]) for x in res.text.splitlines() if x.startswith("data: ")]


def test_conversa_inteira_usa_so_a_chave_do_visitante(api, openai_falsa, caplog):
    caplog.set_level("DEBUG")
    ana = api()
    eventos = enviar(ana, "Onde está o pedido 1002?")
    thread = eventos[0]["thread_id"]
    assert eventos[-2]["text"] == "O pedido 1002 está **em transporte**." and eventos[-1]["type"] == "done"
    eventos = enviar(ana, "Como funciona o reembolso?", thread_id=thread)
    assert "[reembolso.md]" in eventos[-2]["text"]
    eventos = enviar(ana, "O 1004 está atrasado", thread_id=thread)
    assert eventos[-2]["type"] == "interrupt"
    eventos = enviar(ana, "", caminho=f"/chat/{thread}/decisao", decisao="editar", args={"motivo": "8 dias"})
    assert "Ticket TCK-" in eventos[-2]["text"]
    assert ana.get("/tickets").json()[0]["motivo"] == "8 dias"

    assert set(openai_falsa.chaves) == {ANA} and len(openai_falsa.chaves) >= 9
    # O log em DEBUG do cliente HTTP mostra cabeçalhos com a chave já escondida.
    for lugar in (_tudo_que_foi_salvo(), caplog.text, json.dumps(eventos), ana.get(f"/threads/{thread}").text):
        assert ANA not in lugar and DO_SERVIDOR not in lugar


@pytest.mark.parametrize("onde", ["modelo", "embeddings"])
def test_chave_recusada_nao_e_trocada_nem_deixa_rastro(api, openai_falsa, caplog, onde):
    """A OpenAI repete a chave na mensagem de erro, e o LangGraph grava o erro do node."""
    openai_falsa.recusar_embeddings = onde == "embeddings"
    chave = ANA if onde == "embeddings" else RUIM
    eventos = enviar(api(), "Como funciona o reembolso?", chave=chave)
    assert eventos[-1]["type"] == "error" and eventos[-1]["codigo"] == "chave_recusada"
    assert set(openai_falsa.chaves) == {chave}
    salvo = _tudo_que_foi_salvo()
    assert "chave_recusada" in salvo  # o erro foi mesmo gravado: é o caminho que importa
    for lugar in (salvo, caplog.text, json.dumps(eventos)):
        assert chave not in lugar and "Incorrect API key" not in lugar


def test_chave_colada_na_conversa_e_apagada_antes_de_gravar(api):
    ana = api()
    enviar(ana, f"minha chave é {BIA} e meu CPF é 123.456.789-09. E o pedido 1002?")
    salvo = _tudo_que_foi_salvo()
    assert "[CHAVE]" in salvo and "[CPF]" in salvo
    assert BIA not in salvo and "123.456.789-09" not in salvo


def test_um_visitante_nao_alcanca_o_outro(api, openai_falsa):
    ana, bia = api(), api()
    thread = enviar(ana, "O 1004 está atrasado")[0]["thread_id"]
    outra = enviar(bia, "Onde está o pedido 1002?", chave=BIA)[0]["thread_id"]
    chamadas = len(openai_falsa.chaves)

    assert bia.get(f"/threads/{thread}").status_code == 404
    assert enviar(bia, "oi", chave=BIA, thread_id=thread)[0]["codigo"] == "nao_encontrada"
    negado = enviar(bia, "", chave=BIA, caminho=f"/chat/{thread}/decisao", decisao="aprovar")
    assert negado[0]["codigo"] == "nao_encontrada"
    dono = ana.cookies["suporte_visitante"].strip('"').split(".")[0]
    assert bia.get(f"/threads/{dono}:{thread}").status_code == 422
    assert len(openai_falsa.chaves) == chamadas  # nada foi à OpenAI

    assert ana.get(f"/threads/{thread}").json()["pendente"]  # continua esperando a Ana
    enviar(ana, "", caminho=f"/chat/{thread}/decisao", decisao="aprovar")
    assert len(ana.get("/tickets").json()) == 1 and bia.get("/tickets").json() == []
    assert ana.get(f"/threads/{outra}").status_code == 404


def test_cookie_alterado_nao_vale(api):
    ana, intruso = api(), api()
    thread = enviar(ana, "Onde está o pedido 1002?")[0]["thread_id"]
    dono, _, assinatura = ana.cookies["suporte_visitante"].strip('"').partition(".")
    intruso.cookies.set("suporte_visitante", f"{dono}.{assinatura[:-1]}{'0' if assinatura[-1] != '0' else '1'}")
    assert intruso.get(f"/threads/{thread}").status_code == 401
    assert intruso.get("/tickets").status_code == 401


def test_sem_chave_valida_nada_vai_a_openai(api, openai_falsa):
    assert enviar(api(), "oi", chave="")[0]["codigo"] == "precisa_da_chave"
    assert enviar(api(), "oi", chave="minha senha")[0]["codigo"] == "chave_invalida"
    with pytest.raises(ValueError):
        main.app.state.runtime.grafo("visitante", None)
    assert openai_falsa.chaves == []


def test_teto_por_pessoa_e_por_dia(api, monkeypatch):
    monkeypatch.setattr(config, "LIMITES_ATIVOS", True)
    monkeypatch.setattr(config, "CONVERSAS_POR_PESSOA", 1)
    ana = api()
    thread = enviar(ana, "Onde está o pedido 1002?")[0]["thread_id"]
    assert enviar(ana, "Onde está o pedido 1002?")[0]["codigo"] == "muitas_conversas"
    # Limpar o cookie não ajuda: o IP é o mesmo.
    assert enviar(api(), "Onde está o pedido 1002?")[0]["codigo"] == "muitas_conversas"
    assert enviar(ana, "E o 1002?", thread_id=thread)[-1]["type"] == "done"  # a que já existe segue
    monkeypatch.setattr(config, "MENSAGENS_POR_CONVERSA", 2)
    assert enviar(ana, "E o 1002?", thread_id=thread)[0]["codigo"] == "conversa_longa"


def test_o_que_e_do_visitante_some_no_prazo(api, monkeypatch):
    ana = api()
    thread = enviar(ana, "O 1004 está atrasando")[0]["thread_id"]
    enviar(ana, "", caminho=f"/chat/{thread}/decisao", decisao="aprovar")
    assert ana.get("/manutencao").json() == {"ok": True}
    assert "atrasando" in _tudo_que_foi_salvo()  # antes do prazo, nada some

    monkeypatch.setattr(config, "VALIDADE_HORAS", 0)
    assert ana.get(f"/threads/{thread}").status_code == 404
    ana.get("/manutencao")
    assert ana.get("/tickets").json() == [] and "atrasando" not in _tudo_que_foi_salvo()


def test_conversa_do_visitante_nao_vai_para_o_langsmith(openai_falsa, monkeypatch):
    """O LangSmith é de quem hospeda. O tracing continua desligado depois do primeiro evento."""
    from langsmith import utils

    ligado = []
    original = runtime.ModeloSeguro.invoke

    def espiar(self, mensagens):
        ligado.append(utils.tracing_is_enabled())
        return original(self, mensagens)

    monkeypatch.setattr(runtime.ModeloSeguro, "invoke", espiar)
    monkeypatch.setattr(config, "BACKEND", "memory")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:1")
    utils.get_env_var.cache_clear()
    try:
        assert utils.tracing_is_enabled()
        with TestClient(main.app) as ana:
            assert enviar(ana, "Onde está o pedido 1002?")[-1]["type"] == "done"
    finally:
        monkeypatch.undo()
        utils.get_env_var.cache_clear()
    assert len(ligado) == 3 and not any(ligado)


def test_erro_inesperado_nao_mostra_o_motivo(openai_falsa, monkeypatch):
    monkeypatch.setattr(config, "BACKEND", "memory")
    with TestClient(main.app, raise_server_exceptions=False) as ana:
        monkeypatch.setattr(main.app.state.runtime, "limpar", lambda: 1 / 0)
        res = ana.post("/chat", json={"message": "oi"}, headers={"X-OpenAI-Key": ANA})
    assert res.status_code == 500 and res.json()["detail"]["codigo"] == "falha" and "zero" not in res.text


# Publicação


@pytest.mark.parametrize(
    ("mudanca", "motivo"),
    [
        ({"BACKEND": "memory"}, "DATABASE_URL"),
        ({"SEGREDO": "curto"}, "SEGREDO_DEMO"),
        ({"DATABASE_URL": "postgresql://u:s@aws-0.pooler.supabase.com:6543/postgres"}, "6543"),
    ],
)
def test_publicado_sem_configuracao_so_a_gravacao_funciona(monkeypatch, openai_falsa, mudanca, motivo):
    base = {"NA_VERCEL": True, "BACKEND": "postgres", "SEGREDO": "s" * 32, "DATABASE_URL": "postgresql://u:s@banco:5432/x"}
    for nome, valor in {**base, **mudanca}.items():
        monkeypatch.setattr(config, nome, valor)
    assert motivo in config.problema_para_publicar()
    with TestClient(main.app) as visita:
        assert visita.get("/pt").status_code == visita.get("/demo").status_code == 200
        assert visita.get("/health").json()["ao_vivo"] is False
        assert enviar(visita, "oi")[0]["codigo"] == "ao_vivo_indisponivel"
    assert openai_falsa.chaves == []


def test_chave_do_servico_nao_tem_valor_padrao(monkeypatch, openai_falsa):
    monkeypatch.setattr(config, "API_KEY", "")
    monkeypatch.setattr(config, "BACKEND", "memory")
    with TestClient(main.app) as visita:
        for tentativa in ("dev-key", "x"):
            assert visita.post("/chat", json={"message": "oi"}, headers={"X-API-Key": tentativa}).status_code == 401
    assert openai_falsa.chaves == []


@SEM_BANCO
def test_schema_sql_basta_para_publicar(openai_falsa, monkeypatch):
    """Aplica só o arquivo que o Igor cola no Supabase e roda com um usuário que não cria tabela."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.conninfo import conninfo_to_dict

    from beta.db import SEED_PEDIDOS
    from stable.store import SCHEMA_SQL

    sql = SCHEMA_SQL.read_text(encoding="utf-8")
    _no_banco("DROP SCHEMA IF EXISTS suporte CASCADE")
    _no_banco(sql)
    _no_banco(sql)  # rodar de novo não falha nem duplica
    assert [p for (p,) in _no_banco("SELECT id FROM suporte.pedidos ORDER BY id")] == [p[0] for p in SEED_PEDIDOS]
    # Se o LangGraph ganhar uma migração nova, este número muda e o schema.sql precisa acompanhar.
    assert _no_banco("SELECT max(v) FROM suporte.checkpoint_migrations") == [(len(PostgresSaver.MIGRATIONS) - 1,)]
    abertas = _no_banco("SELECT relname FROM pg_class WHERE relnamespace = 'suporte'::regnamespace AND relkind = 'r' AND NOT relrowsecurity")
    assert abertas == []

    _no_banco("DROP OWNED BY demo_teste CASCADE; DROP ROLE demo_teste" if _no_banco("SELECT 1 FROM pg_roles WHERE rolname = 'demo_teste'") else "SELECT 1")
    _no_banco(
        "CREATE ROLE demo_teste LOGIN PASSWORD 'demo' BYPASSRLS; GRANT USAGE ON SCHEMA suporte TO demo_teste; "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA suporte TO demo_teste; "
        "GRANT USAGE ON ALL SEQUENCES IN SCHEMA suporte TO demo_teste"
    )
    c = conninfo_to_dict(config.DATABASE_URL)
    monkeypatch.setattr(config, "DATABASE_URL", f"postgresql://demo_teste:demo@{c['host']}:{c.get('port', 5432)}/{c['dbname']}")
    monkeypatch.setattr(config, "BACKEND", "postgres")
    monkeypatch.setattr(config, "NA_VERCEL", True)
    monkeypatch.setattr(config, "SEGREDO", "s" * 32)
    with TestClient(main.app, base_url="https://testserver") as ana:
        thread = enviar(ana, "O 1004 está atrasado")[0]["thread_id"]
        assert "Ticket TCK-" in enviar(ana, "", caminho=f"/chat/{thread}/decisao", decisao="aprovar")[-2]["text"]
        assert "Secure" in ana.post("/chat", json={"message": "oi"}, headers={"X-OpenAI-Key": ANA}).headers["set-cookie"]


@SEM_BANCO
def test_teto_vale_para_requisicoes_simultaneas(openai_falsa, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from stable.store import LimiteAtingido

    monkeypatch.setattr(config, "LIMITES_ATIVOS", True)
    monkeypatch.setattr(config, "CONVERSAS_POR_PESSOA", 3)
    _no_banco("DROP SCHEMA IF EXISTS suporte CASCADE")

    with runtime.postgres_runtime() as rt:

        def tentar(i):
            try:
                rt.store.registrar_conversa(f"ana:{i}", "ana", "ip")
                return 1
            except LimiteAtingido:
                return 0

        with ThreadPoolExecutor(8) as pessoas:
            assert sum(pessoas.map(tentar, range(12))) == 3
