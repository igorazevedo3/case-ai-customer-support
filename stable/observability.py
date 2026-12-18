# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Observabilidade: tokens, custo e latência por turno de conversa.

Por que medir custo por conversa: em produção, a pergunta não é "quanto custa
um token", e sim "quanto custa atender um cliente". Isso vira métrica de
produto (custo por atendimento vs. custo de um humano).

O LangSmith já mostra tokens por trace. Aqui calculamos no próprio serviço
para devolver na API, logar e, no futuro, impor orçamento por conversa.
"""

import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from langchain_core.callbacks import UsageMetadataCallbackHandler

from stable import config

logger = logging.getLogger("stable")


@dataclass
class TurnMetrics:
    thread_id: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    por_modelo: dict = field(default_factory=dict)


def estimate_cost(usage_by_model: dict) -> float:
    """Custo estimado a partir do uso por modelo e da tabela config.PRICES."""
    total = 0.0
    for model_name, usage in usage_by_model.items():
        # A OpenAI devolve nomes com data (ex.: gpt-6-luna-2026-...). Casamos pelo prefixo.
        price = next((p for k, p in config.PRICES.items() if model_name.startswith(k)), None)
        if price is None:
            logger.warning("sem preço cadastrado para o modelo %s", model_name)
            continue
        total += usage.get("input_tokens", 0) / 1e6 * price["input"]
        total += usage.get("output_tokens", 0) / 1e6 * price["output"]
    return total


@contextmanager
def track_turn(thread_id: str) -> Iterator[tuple[UsageMetadataCallbackHandler, TurnMetrics]]:
    """Uso: with track_turn(tid) as (callback, metrics): graph.invoke(..., {"callbacks": [callback]})

    O callback soma o uso de TODAS as chamadas de LLM do turno (router +
    especialista + idas e voltas das tools). Ao sair, preenche `metrics` e loga.
    """
    callback = UsageMetadataCallbackHandler()
    metrics = TurnMetrics(thread_id=thread_id)
    inicio = time.perf_counter()
    try:
        yield callback, metrics
    finally:
        metrics.latency_ms = int((time.perf_counter() - inicio) * 1000)
        usage = callback.usage_metadata
        metrics.por_modelo = {m: {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)} for m, u in usage.items()}
        metrics.input_tokens = sum(u["input_tokens"] for u in metrics.por_modelo.values())
        metrics.output_tokens = sum(u["output_tokens"] for u in metrics.por_modelo.values())
        metrics.cost_usd = round(estimate_cost(metrics.por_modelo), 6)
        # Log estruturado (JSON): fácil de agregar em qualquer ferramenta de logs.
        logger.info(json.dumps({"evento": "turno", **asdict(metrics)}))
