# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Configuração do Estável.

Tudo que muda entre ambientes vem de variável de ambiente (12-factor):
o mesmo código roda no seu terminal, no CI e num container.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "openai:gpt-6-luna")
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIM = 1536  # dimensão do text-embedding-3-small

# "memory": tudo em RAM (dev/testes, sem infraestrutura).
# "postgres": pedidos, tickets, embeddings (pgvector) e checkpoints no Postgres.
BACKEND = os.getenv("STABLE_BACKEND", "memory")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://lojinha:lojinha@localhost:5432/lojinha")

# Autenticação simples da API. Em produção, troque por um segredo forte.
API_KEY = os.getenv("STABLE_API_KEY", "dev-key")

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
