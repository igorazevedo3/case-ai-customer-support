# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Confere a DATABASE_URL antes de cadastrar na Vercel. Não mostra a senha nem grava nada.

Rodar:  uv run python -m stable.conferir_banco
"""

from getpass import getpass
from urllib.parse import unquote, urlsplit

import psycopg


def problemas_no_texto(url: str) -> list[str]:
    """O que dá para ver sem conectar. Nenhuma mensagem repete o que foi colado."""
    if url != url.strip() or url[:1] in "\"'":
        return ["Há espaço ou aspas no começo ou no fim. Cole só o endereço."]
    try:
        partes = urlsplit(url)
        porta, servidor, usuario, senha = partes.port, partes.hostname or "", partes.username or "", partes.password or ""
    except ValueError:
        return ["O endereço está quebrado. Confira se sobrou [ ] em volta da senha."]
    achados = []
    if partes.scheme not in ("postgresql", "postgres"):
        achados.append("O endereço precisa começar com postgresql://")
    if not usuario.startswith("suporte_app"):
        achados.append("O usuário precisa ser suporte_app. Troque o 'postgres' do começo e mantenha o ponto e o código do projeto.")
    elif servidor.endswith("pooler.supabase.com") and "." not in usuario:
        achados.append("Falta o código do projeto no usuário. Ele fica assim: suporte_app.CODIGO")
    if servidor.startswith("db.") and servidor.endswith("supabase.co"):
        achados.append("Este é o endereço da conexão direta. Em Connect, escolha Session pooler.")
    if porta == 6543:
        achados.append("A porta 6543 é do Transaction pooler. Use a do Session pooler, 5432.")
    if not senha or "[" in unquote(senha) or "PASSWORD" in unquote(senha).upper():
        achados.append("A senha não foi trocada, ou sobrou [ ] em volta dela.")
    return achados


def motivo(erro: Exception) -> str:
    texto = str(erro).lower()
    if "password authentication failed" in texto:
        return "O banco recusou a senha. Use a que o usuario.sql mostrou, e não a do projeto."
    if "tenant" in texto or "not found" in texto:
        return "O Supabase não achou esse usuário. Confira o código do projeto e se o usuario.sql rodou neste mesmo projeto."
    if "resolve" in texto or "translate host" in texto:
        return "O servidor não existe. Copie de novo o endereço em Connect > Session pooler."
    if isinstance(erro, (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName)):
        return "Conectou, mas faltam as tabelas. Rode o schema.sql neste projeto."
    if isinstance(erro, psycopg.errors.InsufficientPrivilege):
        return "Conectou, mas sem permissão nas tabelas. O usuario.sql não rodou até o fim."
    return f"Falhou por outro motivo: {type(erro).__name__}."


def conferir(url: str) -> list[str]:
    if achados := problemas_no_texto(url):
        return achados
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            conn.execute("select 1 from suporte.pedidos limit 1")
            conn.execute("select 1 from suporte.checkpoints limit 1")
    except psycopg.Error as erro:
        return [motivo(erro)]
    return []


if __name__ == "__main__":
    achados = conferir(getpass("Cole a DATABASE_URL e tecle Enter (ela não aparece): "))
    print("\n".join(f"- {a}" for a in achados) or "Tudo certo: conectou e achou as tabelas.")
    raise SystemExit(bool(achados))
