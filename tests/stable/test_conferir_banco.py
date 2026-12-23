# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""O conferidor da DATABASE_URL: aponta o erro certo e nunca repete a senha."""

import os

import psycopg
import pytest

from stable import config
from stable.conferir_banco import conferir, motivo

SENHA = "segredo0123"
CERTA = f"postgresql://suporte_app.abc:{SENHA}@aws-0-us-east-1.pooler.supabase.com:5432/postgres"


@pytest.mark.parametrize(("url", "aviso"), [
    (CERTA.replace("suporte_app", "postgres"), "precisa ser suporte_app"),
    (CERTA.replace("suporte_app.abc", "suporte_app"), "Falta o código do projeto"),
    (CERTA.replace("5432", "6543"), "Transaction pooler"),
    (CERTA.replace(SENHA, "[YOUR-DATABASE-PASSWORD]"), "[ ]"),
    (CERTA.replace(SENHA, f"[{SENHA}]"), "[ ]"),
    (CERTA.replace("aws-0-us-east-1.pooler.supabase.com", "db.abc.supabase.co"), "conexão direta"),
    (f'"{CERTA}"', "aspas"),
    (CERTA + " ", "espaço"),
])
def test_erro_de_digitacao_aparece_sem_conectar(monkeypatch, url, aviso):
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: pytest.fail("não deveria conectar"))
    achados = " ".join(conferir(url))
    assert aviso in achados and SENHA not in achados


@pytest.mark.parametrize(("texto", "aviso"), [
    ('FATAL: password authentication failed for user "suporte_app"', "recusou a senha"),
    ("FATAL: Tenant or user not found", "não achou esse usuário"),
    ("failed to resolve host 'x'", "não existe"),
    (f"algo novo com {SENHA}", "OperationalError"),
])
def test_erro_de_conexao_vira_instrucao(texto, aviso):
    recado = motivo(psycopg.OperationalError(texto))
    assert aviso in recado and SENHA not in recado


@pytest.mark.skipif(os.getenv("STABLE_PG_TESTS") != "1", reason="defina STABLE_PG_TESTS=1 e DATABASE_URL")
def test_com_o_banco_de_verdade(banco_dividido):
    assert conferir(banco_dividido) == []
    assert "recusou a senha" in conferir(banco_dividido.replace("suporte_app:", "suporte_app:x"))[0]
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as conn:
        conn.execute("drop table suporte.checkpoints cascade")
        assert "faltam as tabelas" in conferir(banco_dividido)[0]
        conn.execute("drop schema suporte cascade")
