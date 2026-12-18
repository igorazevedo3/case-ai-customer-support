# case-ai-customer-support

Trilha prática de AI Engineering / FDE construindo **um mesmo produto** em três versões:
um agente de **suporte ao cliente** da loja fictícia **Lojinha Pixel** (e-commerce).

| Versão | Pasta | Objetivo | Conceitos |
|---|---|---|---|
| **Alfa** | `alpha/` | 80/20 de um agente | LLM, tools, loop ReAct, state, memória curta, tracing |
| **Beta** | `beta/` | Agente que o mercado pede | RAG, human-in-the-loop, memória persistente, structured output, evals |
| **Estável** | `stable/` | Arquitetura de empresa | Multi-agente/router, API + chat web, Postgres/pgvector, guardrails, custo por conversa, Docker + CI |

As versões ficam lado a lado (não em branches) para você comparar o que muda entre elas.

## Setup

```bash
uv sync                      # instala dependências
cp .env.example .env         # depois preencha as chaves no .env
```

## Rodar

```bash
uv run python -m alpha.chat           # chat no terminal (alto nível)
uv run python -m alpha.chat --graph   # chat no terminal (baixo nível)
uv run python -m beta.chat            # Beta: RAG, aprovação humana, memória persistente
uv run uvicorn stable.api.main:app   # Estável: API + chat web em http://127.0.0.1:8000
uv run langgraph dev                  # LangGraph Studio (visual) no navegador
./scripts/verify.sh                   # gate: compila + testes (sem custo)
uv run python -m beta.evals.run_evals # evals no LangSmith (centavos)
```

Roteiros de estudo: [`alpha/README.md`](alpha/README.md) · [`beta/README.md`](beta/README.md) · [`stable/README.md`](stable/README.md).

## Stack

- `langchain` — abstrações (modelos, tools, `create_agent`)
- `langgraph` — runtime de agentes como grafos com estado
- `langchain-openai` — integração com a OpenAI
- `langsmith` — tracing / observabilidade
- `langgraph-cli` (dev) — servidor local + LangGraph Studio
- `fastapi` + `uvicorn` — API do Estável
- Postgres + `pgvector` (`psycopg`, `langchain-postgres`, `langgraph-checkpoint-postgres`) — dados, embeddings e checkpoints do Estável
