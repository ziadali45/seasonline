import os
import stat
from pathlib import Path

import pytest

from seasonline.errors import InputError, StorageError
from seasonline.specs import all_entities
from seasonline.store import MIGRATIONS, Store
from tests.factories import refused


def test_migrations_contiguous_and_applied(store: Store) -> None:
    assert [v for v, _, _ in MIGRATIONS] == list(range(1, len(MIGRATIONS) + 1))
    assert store.schema_version() == MIGRATIONS[-1][0]


def test_all_spec_tables_exist(store: Store) -> None:
    tables = {
        row["name"]
        for row in store.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    for spec in all_entities():
        assert spec.table in tables
    assert "audit_log" in tables


def test_database_file_is_0600(db_path: Path) -> None:
    store = Store.open(db_path)
    try:
        mode = stat.S_IMODE(os.stat(db_path).st_mode)
        assert mode == 0o600
    finally:
        store.close()


def test_transaction_rolls_back_on_error(store: Store) -> None:
    with pytest.raises(RuntimeError), store.transaction():
        store.execute(
            "INSERT INTO leagues (status, created_at, updated_at, name, code)"
            " VALUES ('active', 't', 't', 'X', 'X')"
        )
        raise RuntimeError("boom")
    assert store.scalar("SELECT COUNT(*) FROM leagues") == 0


def test_nested_transaction_joins_outer(store: Store) -> None:
    with store.transaction():
        store.execute(
            "INSERT INTO leagues (status, created_at, updated_at, name, code)"
            " VALUES ('active', 't', 't', 'X', 'X')"
        )
        with store.transaction():
            store.execute(
                "INSERT INTO leagues (status, created_at, updated_at, name, code)"
                " VALUES ('active', 't', 't', 'Y', 'Y')"
            )
    assert store.scalar("SELECT COUNT(*) FROM leagues") == 2


def test_audit_chain_verifies_and_detects_tamper(store: Store) -> None:
    with store.transaction():
        store.audit(actor="sec", action="create", entity="league", entity_id=1,
                    detail={"a": 1}, at="2026-08-01T09:00:00Z")
        store.audit(actor="sec", action="update", entity="league", entity_id=1,
                    detail={"b": 2}, at="2026-08-01T09:01:00Z")
    ok, rows, head = store.verify_audit_chain()
    assert ok and rows == 2 and len(head) == 64
    store.execute("UPDATE audit_log SET detail = '{\"a\": 999}' WHERE id = 1")
    ok, broken_at, _ = store.verify_audit_chain()
    assert not ok and broken_at == 1


def test_audit_requires_actor(store: Store) -> None:
    with refused("actor_required", InputError), store.transaction():
        store.audit(actor="  ", action="create", entity="league",
                    entity_id=1, detail={}, at="2026-08-01T09:00:00Z")


def test_savepoint_rolls_back_one_row(store: Store) -> None:
    with store.transaction():
        store.execute(
            "INSERT INTO leagues (status, created_at, updated_at, name, code)"
            " VALUES ('active', 't', 't', 'Keep', 'K')"
        )
        with pytest.raises(RuntimeError), store.savepoint("row_1"):
            store.execute(
                "INSERT INTO leagues (status, created_at, updated_at, name, code)"
                " VALUES ('active', 't', 't', 'Drop', 'D')"
            )
            raise RuntimeError("bad row")
    names = [row["name"] for row in store.query("SELECT name FROM leagues ORDER BY id")]
    assert names == ["Keep"]


def test_savepoint_rejects_bad_identifier(store: Store) -> None:
    with refused("savepoint_name", StorageError), store.savepoint("x; DROP TABLE leagues"):
        pass


def test_scalar_int_counts_and_nulls(store: Store) -> None:
    assert store.scalar_int("SELECT COUNT(*) FROM leagues") == 0
    assert store.scalar_int("SELECT NULL") == 0
    assert store.scalar_int("SELECT 42") == 42
    assert store.scalar("SELECT 'text'") == "text"
    assert store.scalar("SELECT NULL") is None


def test_union_rows_combines_checks(store: Store) -> None:
    rows = store.union_rows([
        ("SELECT 'leagues' AS name, (SELECT COUNT(*) FROM leagues) AS n", ()),
        ("SELECT 'teams' AS name, (SELECT COUNT(*) FROM teams) AS n", ()),
    ])
    assert {row["name"]: row["n"] for row in rows} == {"leagues": 0, "teams": 0}
    assert store.union_rows([]) == []


def test_audit_chain_links_genesis(store: Store) -> None:
    with store.transaction():
        store.audit(actor="sec", action="create", entity="league",
                    entity_id=1, detail={"code": "CL"}, at="2026-08-01T09:00:00Z")
        store.audit(actor="sec", action="update", entity="league",
                    entity_id=1, detail={}, at="2026-08-01T10:00:00Z")
    rows = store.query("SELECT * FROM audit_log ORDER BY id")
    assert rows[0]["prev_hash"] == "0" * 64
    assert rows[1]["prev_hash"] == rows[0]["hash"]
    ok, count, head = store.verify_audit_chain()
    assert ok and count == 2 and head == rows[1]["hash"]


def test_transaction_rollback_discards_audit(store: Store) -> None:
    with pytest.raises(RuntimeError), store.transaction():
        store.audit(actor="sec", action="create", entity="league",
                    entity_id=1, detail={}, at="2026-08-01T09:00:00Z")
        raise RuntimeError("abort")
    assert store.scalar_int("SELECT COUNT(*) FROM audit_log") == 0
    ok, count, _ = store.verify_audit_chain()
    assert ok and count == 0


def test_query_one_and_execute_rowid(store: Store) -> None:
    with store.transaction():
        rowid = store.execute(
            "INSERT INTO leagues (status, created_at, updated_at, name, code)"
            " VALUES ('active', 't', 't', 'City', 'CL')"
        )
    assert rowid == 1
    row = store.query_one("SELECT * FROM leagues WHERE id = ?", (rowid,))
    assert row is not None and row["name"] == "City"
    assert store.query_one("SELECT * FROM leagues WHERE id = 99") is None


def test_newer_schema_refused(tmp_path) -> None:
    import sqlite3

    path = tmp_path / "future.db"
    store = Store.open(path)
    store.close()
    conn = sqlite3.connect(str(path))
    conn.execute(
        "UPDATE schema_meta SET value = '999' WHERE key = 'schema_version'"
    )
    conn.commit()
    conn.close()
    with refused("schema_too_new", StorageError, "newer"):
        Store.open(path)
