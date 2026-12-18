# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Camada de dados: pedidos e tickets.

PADRÃO REPOSITORY: o resto do código conversa com a interface `Store`, não
com o banco. Assim trocamos Postgres por memória (testes/dev) sem mexer nas
tools nem no grafo.
"""

import threading
from typing import Protocol

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from beta.db import SEED_PEDIDOS  # reuso: mesmos dados de exemplo do Beta


class Store(Protocol):
    def get_pedido(self, pedido_id: str) -> dict | None: ...
    def criar_ticket(self, pedido_id: str, motivo: str) -> int: ...
    def listar_tickets(self) -> list[dict]: ...


def _seed_dicts() -> dict[str, dict]:
    campos = ("id", "cliente", "status", "itens", "valor", "data_compra", "previsao_entrega")
    return {p[0]: dict(zip(campos, p)) for p in SEED_PEDIDOS}


class MemoryStore:
    """Implementação em memória. Thread-safe porque a API atende requisições em paralelo."""

    def __init__(self):
        self._pedidos = _seed_dicts()
        self._tickets: list[dict] = []
        self._lock = threading.Lock()

    def get_pedido(self, pedido_id: str) -> dict | None:
        pedido = self._pedidos.get(pedido_id)
        return dict(pedido) if pedido else None

    def criar_ticket(self, pedido_id: str, motivo: str) -> int:
        with self._lock:
            ticket_id = len(self._tickets) + 1
            self._tickets.append({"id": ticket_id, "pedido_id": pedido_id, "motivo": motivo})
            return ticket_id

    def listar_tickets(self) -> list[dict]:
        return list(self._tickets)


SCHEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    id TEXT PRIMARY KEY,
    cliente TEXT NOT NULL,
    status TEXT NOT NULL,
    itens JSONB NOT NULL,
    valor NUMERIC(10, 2) NOT NULL,
    data_compra DATE NOT NULL,
    previsao_entrega DATE
);
CREATE TABLE IF NOT EXISTS tickets (
    id SERIAL PRIMARY KEY,
    pedido_id TEXT NOT NULL REFERENCES pedidos(id),
    motivo TEXT NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class PostgresStore:
    """Implementação Postgres com pool de conexões.

    Pool: abrir conexão é caro; o pool mantém algumas abertas e reaproveita
    entre requisições. `with pool.connection()` devolve a conexão ao pool e
    faz commit (ou rollback em erro) automaticamente.
    """

    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def setup(self) -> None:
        """Cria tabelas e insere os pedidos de exemplo (idempotente)."""
        with self.pool.connection() as conn:
            conn.execute(SCHEMA)
            for p in _seed_dicts().values():
                conn.execute(
                    """INSERT INTO pedidos VALUES (%(id)s, %(cliente)s, %(status)s, %(itens)s,
                       %(valor)s, %(data_compra)s, %(previsao_entrega)s)
                       ON CONFLICT (id) DO NOTHING""",
                    {**p, "itens": Jsonb(p["itens"])},
                )

    def get_pedido(self, pedido_id: str) -> dict | None:
        with self.pool.connection() as conn:
            row = conn.cursor(row_factory=dict_row).execute(
                "SELECT * FROM pedidos WHERE id = %s", (pedido_id,)
            ).fetchone()
        if row is None:
            return None
        # Tipos do Postgres (Decimal, date) -> tipos simples, iguais ao MemoryStore.
        row["valor"] = float(row["valor"])
        for campo in ("data_compra", "previsao_entrega"):
            row[campo] = row[campo].isoformat() if row[campo] else None
        return row

    def criar_ticket(self, pedido_id: str, motivo: str) -> int:
        with self.pool.connection() as conn:
            return conn.execute(
                "INSERT INTO tickets (pedido_id, motivo) VALUES (%s, %s) RETURNING id",
                (pedido_id, motivo),
            ).fetchone()["id"]  # o pool usa dict_row (exigência do PostgresSaver)

    def listar_tickets(self) -> list[dict]:
        with self.pool.connection() as conn:
            rows = conn.cursor(row_factory=dict_row).execute(
                "SELECT id, pedido_id, motivo FROM tickets ORDER BY id"
            ).fetchall()
        return rows
