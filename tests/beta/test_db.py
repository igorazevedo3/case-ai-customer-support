import sqlite3

import pytest

from beta import db


def test_conexoes_sao_fechadas(monkeypatch):
    abertas = []
    original = db.connect

    def espiao():
        conn = original()
        abertas.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", espiao)
    db.get_pedido("1001")
    db.criar_ticket("1001", "teste")
    db.listar_tickets()

    assert len(abertas) == 3
    for conn in abertas:
        with pytest.raises(sqlite3.ProgrammingError):  # usar conexão fechada levanta erro
            conn.execute("SELECT 1")


def test_ticket_persiste_entre_conexoes():
    db.criar_ticket("1002", "atraso")
    assert db.listar_tickets()[0]["motivo"] == "atraso"
