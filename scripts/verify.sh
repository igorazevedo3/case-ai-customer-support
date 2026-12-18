#!/usr/bin/env bash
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
