# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Camada de dados: pedidos, tickets e conversas.

PADRÃO REPOSITORY: o resto do código conversa com a interface `Store`, não
com o banco. Assim trocamos Postgres por memória (testes/dev) sem mexer nas
tools nem no grafo.

DONO: todo ticket e toda conversa pertencem a alguém. Não existe consulta de
ticket sem dono, então esquecer o filtro é um erro de código, e não um vazamento.
"""

import threading
import time
from pathlib import Path
from typing import Protocol

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from beta.db import SEED_PEDIDOS  # reuso: mesmos dados de exemplo do Beta
from stable import config

# Quem usa a API com a chave do serviço (X-API-Key). Não tem limite nem vencimento.
SERVICO = "servico"


class LimiteAtingido(Exception):
    """A pessoa ou a demo chegou ao teto de conversas do período."""


class Store(Protocol):
    def get_pedido(self, pedido_id: str) -> dict | None: ...
    def criar_ticket(self, dono: str, pedido_id: str, motivo: str) -> int: ...
    def listar_tickets(self, dono: str) -> list[dict]: ...
    def registrar_conversa(self, ident: str, dono: str, ip_hash: str) -> None: ...
    def conversa_existe(self, ident: str) -> bool: ...
    def conversas_vencidas(self) -> list[str]: ...
    def apagar_conversa(self, ident: str) -> None: ...
    def apagar_tickets_vencidos(self) -> None: ...


def _seed_dicts() -> dict[str, dict]:
    campos = ("id", "cliente", "status", "itens", "valor", "data_compra", "previsao_entrega")
    return {p[0]: dict(zip(campos, p)) for p in SEED_PEDIDOS}


def _conferir_teto(da_pessoa: int, do_dia: int) -> None:
    if config.LIMITES_ATIVOS and (da_pessoa >= config.CONVERSAS_POR_PESSOA or do_dia >= config.CONVERSAS_POR_DIA):
        raise LimiteAtingido


class MemoryStore:
    """Implementação em memória. Thread-safe porque a API atende requisições em paralelo."""

    def __init__(self):
        self._pedidos = _seed_dicts()
        self._tickets: list[dict] = []
        self._proximo = 1
        self._conversas: dict[str, dict] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _corte() -> float:
        return time.time() - config.VALIDADE_HORAS * 3600

    def get_pedido(self, pedido_id: str) -> dict | None:
        pedido = self._pedidos.get(pedido_id)
        return dict(pedido) if pedido else None

    def criar_ticket(self, dono: str, pedido_id: str, motivo: str) -> int:
        with self._lock:
            ticket_id, self._proximo = self._proximo, self._proximo + 1
            self._tickets.append(
                {"id": ticket_id, "pedido_id": pedido_id, "motivo": motivo, "dono": dono, "em": time.time()}
            )
            return ticket_id

    def listar_tickets(self, dono: str) -> list[dict]:
        return [{k: t[k] for k in ("id", "pedido_id", "motivo")} for t in list(self._tickets) if t["dono"] == dono]

    def registrar_conversa(self, ident: str, dono: str, ip_hash: str) -> None:
        with self._lock:
            ativas = [c for c in self._conversas.values() if c["em"] > self._corte()]
            minhas = [c for c in ativas if c["dono"] == dono or c["ip_hash"] == ip_hash]
            _conferir_teto(len(minhas), len(ativas))
            self._conversas[ident] = {"dono": dono, "ip_hash": ip_hash, "em": time.time()}

    def conversa_existe(self, ident: str) -> bool:
        conversa = self._conversas.get(ident)
        return bool(conversa) and conversa["em"] > self._corte()

    def conversas_vencidas(self) -> list[str]:
        return [i for i, c in list(self._conversas.items()) if c["em"] <= self._corte()]

    def apagar_conversa(self, ident: str) -> None:
        self._conversas.pop(ident, None)

    def apagar_tickets_vencidos(self) -> None:
        with self._lock:
            self._tickets = [t for t in self._tickets if t["dono"] == SERVICO or t["em"] > self._corte()]


SCHEMA_SQL = Path(__file__).parent / "schema.sql"
TRAVA = 7_340_021  # número fixo e arbitrário, que identifica a trava do teto no Postgres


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
            conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
            conn.execute("SET search_path TO suporte")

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

    def criar_ticket(self, dono: str, pedido_id: str, motivo: str) -> int:
        with self.pool.connection() as conn:
            return conn.execute(
                "INSERT INTO tickets (dono, pedido_id, motivo) VALUES (%s, %s, %s) RETURNING id",
                (dono, pedido_id, motivo),
            ).fetchone()["id"]  # o pool usa dict_row (exigência do PostgresSaver)

    def listar_tickets(self, dono: str) -> list[dict]:
        with self.pool.connection() as conn:
            rows = conn.cursor(row_factory=dict_row).execute(
                "SELECT id, pedido_id, motivo FROM tickets WHERE dono = %s ORDER BY id", (dono,)
            ).fetchall()
        return rows

    def registrar_conversa(self, ident: str, dono: str, ip_hash: str) -> None:
        """Conta e grava sob a mesma trava: duas requisições juntas não passam as duas."""
        with self.pool.connection() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (TRAVA,))
            n = conn.execute(
                """SELECT count(*) AS do_dia, count(*) FILTER (WHERE dono = %s OR ip_hash = %s) AS da_pessoa
                   FROM conversas WHERE criada_em > now() - make_interval(hours => %s)""",
                (dono, ip_hash, config.VALIDADE_HORAS),
            ).fetchone()
            _conferir_teto(n["da_pessoa"], n["do_dia"])
            conn.execute("INSERT INTO conversas (id, dono, ip_hash) VALUES (%s, %s, %s)", (ident, dono, ip_hash))

    def conversa_existe(self, ident: str) -> bool:
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT 1 FROM conversas WHERE id = %s AND criada_em > now() - make_interval(hours => %s)",
                (ident, config.VALIDADE_HORAS),
            ).fetchone() is not None

    def conversas_vencidas(self) -> list[str]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                """SELECT id FROM conversas WHERE criada_em <= now() - make_interval(hours => %s)
                   ORDER BY criada_em LIMIT 50""",
                (config.VALIDADE_HORAS,),
            ).fetchall()
        return [r["id"] for r in rows]

    def apagar_conversa(self, ident: str) -> None:
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM conversas WHERE id = %s", (ident,))

    def apagar_tickets_vencidos(self) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "DELETE FROM tickets WHERE dono <> %s AND criado_em <= now() - make_interval(hours => %s)",
                (SERVICO, config.VALIDADE_HORAS),
            )
