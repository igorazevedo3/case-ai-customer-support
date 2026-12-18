#!/usr/bin/env bash
# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.
# Gate canônico: rode antes de dizer que algo terminou.
# Determinístico e sem custo (não chama a OpenAI). Evals ficam à parte:
#   uv run python -m beta.evals.run_evals
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> compilando (erros de sintaxe/import)"
uv run python -m compileall -q alpha beta stable tests

echo "==> testes"
uv run pytest -q

echo "OK"
