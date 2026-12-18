# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

# Imagem da API do Estável.
#   docker build -t lojinha-suporte .
#   docker compose up        (sobe Postgres + API; ver docker-compose.yml)
FROM python:3.12-slim

# uv: instala dependências a partir do uv.lock (build reprodutível).
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Camada de dependências separada do código: muda pouco, o Docker reaproveita o cache.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alpha ./alpha
COPY beta ./beta
COPY stable ./stable

# Usuário sem privilégios: se a aplicação for comprometida, o estrago é menor.
RUN useradd --create-home app
USER app

ENV STABLE_BACKEND=postgres
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["/app/.venv/bin/uvicorn", "stable.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
