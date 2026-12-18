# Case de estudo "case-ai-customer-support" — idealizado por Igor (github.com/igorazevedo3),
# desenvolvido com apoio de IA (Claude Code). Projeto educacional; dados e loja são fictícios.

"""Banco SQLite da loja: pedidos e tickets.

Por que SQLite: vem embutido no Python (zero dependência) e é um banco real
com SQL — a mesma lógica vale para Postgres no Estável.

O banco é criado e populado automaticamente no primeiro acesso.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from beta import config

SEED_PEDIDOS = [
    ("1001", "Ana Souza", "entregue", ["Fone Bluetooth X200"], 249.90, "2026-12-01", "2026-12-06"),
    ("1002", "Bruno Lima", "em transporte", ["Teclado Mecânico K7", "Mouse Gamer M3"], 589.80, "2026-12-12", "2026-12-20"),
    ("1003", "Carla Mendes", "aguardando pagamento", ["Monitor 27 polegadas"], 1399.00, "2026-12-17", None),
    ("1004", "Diego Rocha", "atrasado", ["Smartwatch S5"], 899.00, "2026-12-02", "2026-12-10"),
    ("1005", "Elisa Prado", "entregue", ["Notebook Pixel Air 14"], 4299.00, "2026-11-20", "2026-11-27"),
]


def connect() -> sqlite3.Connection:
    """Abre conexão e garante que o schema e os dados de exemplo existem."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row  # permite acessar colunas por nome
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pedidos (
            id TEXT PRIMARY KEY, cliente TEXT, status TEXT, itens TEXT,
            valor REAL, data_compra TEXT, previsao_entrega TEXT
        );
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, pedido_id TEXT, motivo TEXT,
            criado_em TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    if conn.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO pedidos VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(p[0], p[1], p[2], json.dumps(p[3], ensure_ascii=False), *p[4:]) for p in SEED_PEDIDOS],
        )
        conn.commit()
    return conn


@contextmanager
def _transacao() -> Iterator[sqlite3.Connection]:
    """Abre conexão, faz commit (ou rollback em erro) e SEMPRE fecha.

    Pegadinha do sqlite3: `with sqlite3.connect(...) as conn` só faz
    commit/rollback — NÃO fecha a conexão. Por isso o `finally: close()`.
    """
    conn = connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def get_pedido(pedido_id: str) -> dict | None:
    with _transacao() as conn:
        row = conn.execute("SELECT * FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
    if row is None:
        return None
    pedido = dict(row)
    pedido["itens"] = json.loads(pedido["itens"])
    return pedido


def criar_ticket(pedido_id: str, motivo: str) -> int:
    with _transacao() as conn:
        cur = conn.execute(
            "INSERT INTO tickets (pedido_id, motivo) VALUES (?, ?)", (pedido_id, motivo)
        )
        return cur.lastrowid


def listar_tickets() -> list[dict]:
    with _transacao() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM tickets ORDER BY id")]
