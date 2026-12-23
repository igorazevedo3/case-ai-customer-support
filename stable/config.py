# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Configuração do Estável.

Tudo que muda entre ambientes vem de variável de ambiente (12-factor):
o mesmo código roda no seu terminal, no CI e num container.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "openai:gpt-6-luna")
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIM = 1536  # dimensão do text-embedding-3-small

# "memory": tudo em RAM (dev/testes, sem infraestrutura).
# "postgres": pedidos, tickets, embeddings (pgvector) e checkpoints no Postgres.
# Na Vercel, a memória não é compartilhada entre as cópias da função: lá vale o Postgres.
NA_VERCEL = bool(os.getenv("VERCEL"))
BACKEND = os.getenv("STABLE_BACKEND") or ("postgres" if NA_VERCEL and os.getenv("DATABASE_URL") else "memory")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://lojinha:lojinha@localhost:5432/lojinha")

# Quem apresenta esta chave (X-API-Key) usa a OPENAI_API_KEY do servidor, na conta do dono.
# Sem valor padrão, de propósito: sem ela, só entra quem traz a própria chave da OpenAI.
API_KEY = os.getenv("STABLE_API_KEY", "")

# Demo pública: cada visitante usa a própria chave e só vê o que é seu.
SEGREDO = os.getenv("SEGREDO_DEMO", "")  # assina o cookie da visita
VALIDADE_HORAS = 24
LIMITES_ATIVOS = os.getenv("LIMITES_DEMO", "1" if NA_VERCEL else "0") != "0"
CONVERSAS_POR_PESSOA = 20
CONVERSAS_POR_DIA = 300
MENSAGENS_POR_CONVERSA = 30


def problema_para_publicar() -> str | None:
    """O que falta para o uso ao vivo na Vercel. A página do case e a gravação abrem sem nada disso."""
    if not NA_VERCEL:
        return None
    if BACKEND != "postgres":
        return "DATABASE_URL não foi definida"
    if len(SEGREDO) < 32:
        return "SEGREDO_DEMO precisa ter pelo menos 32 caracteres"
    partes = urlsplit(DATABASE_URL)
    if (partes.hostname or "").endswith("pooler.supabase.com") and partes.port == 6543:
        return "DATABASE_URL usa o Transaction pooler (6543), que ignora o schema. Use o Session pooler (5432)"
    return None

# Reuso: a base de conhecimento é a mesma do Beta.
KNOWLEDGE_DIR = Path(__file__).parent.parent / "beta" / "knowledge"

AGENT_MAX_TOKENS = int(os.getenv("AGENT_MAX_TOKENS", "4000"))
ROUTER_MAX_TOKENS = 1000
SENSITIVE_TOOLS = {"abrir_ticket"}

# Preço por 1M de tokens (US$), da página oficial da OpenAI em 2026-12-18.
# Usado para estimar custo por conversa. Atualize quando trocar de modelo.
PRICES = {
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-5.4-mini": {"input": 0.75, "output": 4.50},
    "gpt-5.4-nano": {"input": 0.20, "output": 1.25},
}
