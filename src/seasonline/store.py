"""SQLite store: migrations, transactions, hash-chained audit.

One transaction boundary per multi-row write: :meth:`Store.transaction`
issues ``BEGIN IMMEDIATE`` (nested calls join the outer transaction), and
domain code re-reads state inside that lock before writing, so a
check-then-write race cannot slip between the check and the write.

Migrations are append-only and contiguity-checked: version N+1 may only be
added after N, never edited in place.  The audit log is hash-chained -- each
row carries the SHA-256 of the previous row plus its own payload -- so a
tampered or deleted history row breaks verification loudly.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import quote

from seasonline.errors import StorageError, require_actor
from seasonline.specs import Entity, Field, all_entities

Row = dict[str, Any]

_SQL_TYPES = {
    "text": "TEXT",
    "choice": "TEXT",
    "date": "TEXT",
    "time": "TEXT",
    "int": "INTEGER",
    "cents": "INTEGER",
    "bool": "INTEGER",
    "ref": "INTEGER",
}

def _added_table(table: str, columns: str) -> str:
    """CREATE TABLE for a post-genesis entity: shared audit columns once."""
    return (f'CREATE TABLE IF NOT EXISTS "{table}" ('
            '"id" INTEGER PRIMARY KEY AUTOINCREMENT, '
            '"status" TEXT NOT NULL, "created_at" TEXT NOT NULL, '
            f'"updated_at" TEXT NOT NULL, {columns})')


# Append-only migration ledger.  Each entry is (version, description, sql).
# Version 1 creates every spec table; later versions only add, never rewrite.
MIGRATIONS: tuple[tuple[int, str, str], ...] = (
    (1, "spec tables and audit log", ""),  # DDL generated from specs below
    (2, "audit actor index", "CREATE INDEX IF NOT EXISTS audit_actor_idx ON audit_log(actor)"),
    (3, "fixture division date index",
     "CREATE INDEX IF NOT EXISTS fixtures_div_date_idx ON fixtures(division_id, scheduled_on)"),
    (4, "registration season index",
     "CREATE INDEX IF NOT EXISTS registrations_season_idx ON registrations(season_id, status)"),
    (5, "invoice team due index",
     "CREATE INDEX IF NOT EXISTS invoices_team_due_idx ON invoices(team_id, due_on)"),
    (6, "team sheet table", _added_table("team_sheets",
        '"fixture_id" INTEGER NOT NULL REFERENCES "fixtures"(id), '
        '"team_id" INTEGER NOT NULL REFERENCES "teams"(id), '
        '"submitted_on" TEXT NOT NULL, "formation" TEXT, '
        '"captain_player_id" INTEGER REFERENCES "players"(id), '
        '"starters" TEXT NOT NULL, "substitutes" TEXT, "notes" TEXT, '
        'UNIQUE ("fixture_id", "team_id")')),
    (7, "honours ceremony table", _added_table("honours_ceremonies",
        '"season_id" INTEGER NOT NULL REFERENCES "seasons"(id), '
        '"bracket_id" INTEGER NOT NULL REFERENCES "playoff_brackets"(id), '
        '"held_on" TEXT NOT NULL, '
        '"venue_id" INTEGER REFERENCES "venues"(id), '
        '"champion_team_id" INTEGER REFERENCES "teams"(id), '
        '"runner_up_team_id" INTEGER REFERENCES "teams"(id), '
        '"third_place_team_id" INTEGER REFERENCES "teams"(id), '
        '"notes" TEXT, UNIQUE ("bracket_id")')),
    (8, "write-off request table", _added_table("write_off_requests",
        '"invoice_id" INTEGER NOT NULL REFERENCES "invoices"(id), '
        '"amount_cents" INTEGER NOT NULL CHECK ("amount_cents" >= 1), '
        '"reason" TEXT NOT NULL, "requested_by" TEXT NOT NULL, '
        '"requested_on" TEXT NOT NULL, "decided_by" TEXT, '
        '"decided_on" TEXT, "decision_notes" TEXT, '
        '"credit_note_id" INTEGER REFERENCES "credit_notes"(id)')),
)

GENESIS_HASH = "0" * 64


def _column_sql(entity: Entity, item: Field) -> str:
    sql_type = _SQL_TYPES[item.kind]
    parts = [f'"{item.name}"', sql_type]
    if item.required and not item.derived:
        parts.append("NOT NULL")
    if item.kind == "ref":
        from seasonline.specs import entity as lookup

        parts.append(f'REFERENCES "{lookup(item.ref).table}"(id)')
    if item.kind == "choice":
        allowed = ", ".join("'" + choice.replace("'", "''") + "'" for choice in item.choices)
        parts.append(f"CHECK (\"{item.name}\" IS NULL OR \"{item.name}\" IN ({allowed}))")
    if item.minimum is not None:
        parts.append(f'CHECK ("{item.name}" IS NULL OR "{item.name}" >= {item.minimum})')
    if item.maximum is not None:
        parts.append(f'CHECK ("{item.name}" IS NULL OR "{item.name}" <= {item.maximum})')
    return " ".join(parts)


def create_table_sql(entity: Entity) -> str:
    columns = [
        '"id" INTEGER PRIMARY KEY AUTOINCREMENT',
        '"status" TEXT NOT NULL',
        '"created_at" TEXT NOT NULL',
        '"updated_at" TEXT NOT NULL',
    ]
    columns.extend(_column_sql(entity, item) for item in entity.fields)
    for unique in entity.unique:
        cols = ", ".join(f'"{name}"' for name in unique)
        columns.append(f"UNIQUE ({cols})")
    body = ",\n    ".join(columns)
    return f'CREATE TABLE IF NOT EXISTS "{entity.table}" (\n    {body}\n)'


AUDIT_DDL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    detail TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
)
"""

META_DDL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
)
"""


class Store:
    """Owns the SQLite connection; the only module that talks to sqlite3."""

    def __init__(self, conn: sqlite3.Connection, path: Path) -> None:
        self._conn = conn
        self.path = path
        self._depth = 0
        self._closed = False

    @classmethod
    def open(cls, path: Path | str) -> Store:
        db_path = Path(path)
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        store = cls(conn, db_path)
        store._migrate()
        if str(db_path) != ":memory:":
            os.chmod(db_path, 0o600)
        return store

    def __enter__(self) -> Store:
        return self

    def __exit__(self, exc_type: type[BaseException] | None,
                 exc: BaseException | None,
                 traceback: TracebackType | None) -> None:
        self.close()

    @classmethod
    def open_readonly(cls, path: Path | str) -> Store:
        """Open an existing database without migrating or chmodding it.

        Backup verification must never mutate the evidence it judges:
        a read-only connection cannot apply migrations, checkpoint a
        WAL into the file, or repair anything silently.
        """
        db_path = Path(path)
        uri = "file:" + quote(str(db_path)) + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return cls(conn, db_path)

    def close(self) -> None:
        if not self._closed:
            self._conn.close()
            self._closed = True

    def backup_to(self, destination: Path) -> None:
        """Copy the live database through SQLite's online backup API."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(destination))
        try:
            self._conn.backup(target)
        finally:
            target.close()

    # -- migrations -----------------------------------------------------
    def _migrate(self) -> None:
        versions = [version for version, _, _ in MIGRATIONS]
        if versions != list(range(1, len(versions) + 1)):
            raise StorageError("migration_gap", "migration versions must be contiguous from 1")
        self._conn.execute(META_DDL)
        current = self._schema_version_value()
        if current > versions[-1]:
            raise StorageError("schema_too_new",
                f"database schema {current} is newer than supported {versions[-1]}",
            )
        for version, _description, sql in [
                migration for migration in MIGRATIONS
                if migration[0] > current]:
            with self.transaction():
                if version == 1:
                    for entity in all_entities():
                        self._conn.execute(create_table_sql(entity))
                    self._conn.execute(AUDIT_DDL)
                elif sql:
                    self._conn.execute(sql)
                self._conn.execute(
                    "INSERT INTO schema_meta(key, value) VALUES ('schema_version', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(version),),
                )

    def _schema_version_value(self) -> int:
        """Stored schema version, 0 before the first migration stamps it."""
        row = self._conn.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()
        return int(row[0]) if row else 0

    def schema_version(self) -> int:
        return self._schema_version_value()

    # -- transactions ---------------------------------------------------
    @contextmanager
    def transaction(self) -> Iterator[None]:
        """One write boundary; nested blocks join the outer transaction."""
        if self._depth > 0:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self._conn.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")
        finally:
            self._depth = 0

    @contextmanager
    def savepoint(self, name: str) -> Iterator[None]:
        """Per-row savepoint for imports; identifier is a closed pattern."""
        if not name.replace("_", "").isalnum() or not name[0].isalpha():
            raise StorageError("savepoint_name", f"invalid savepoint name {name!r}")
        self._conn.execute(f"SAVEPOINT {name}")
        try:
            yield
        except BaseException:
            self._conn.execute(f"ROLLBACK TO {name}")
            self._conn.execute(f"RELEASE {name}")
            raise
        else:
            self._conn.execute(f"RELEASE {name}")

    # -- queries --------------------------------------------------------
    def query(self, sql: str, params: Sequence[object] = ()) -> list[Row]:
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def query_one(self, sql: str, params: Sequence[object] = ()) -> Row | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Sequence[object] = ()) -> object:
        row = self._conn.execute(sql, tuple(params)).fetchone()
        return row[0] if row else None

    def scalar_int(self, sql: str, params: Sequence[object] = ()) -> int:
        """Count/sum scalar as int; NULL and missing rows read as zero."""
        value = self.scalar(sql, params)
        return value if isinstance(value, int) else 0

    def execute(self, sql: str, params: Sequence[object] = ()) -> int:
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.lastrowid or 0

    def union_rows(self, parts: Sequence[tuple[str, Sequence[object]]]) -> list[Row]:
        """Run same-shaped SELECTs as one UNION ALL (catalogue scans)."""
        if not parts:
            return []
        sql = " UNION ALL ".join(part for part, _ in parts)
        params: list[object] = []
        for _part, values in parts:
            params.extend(values)
        return self.query(sql, params)

    # -- audit ----------------------------------------------------------
    @staticmethod
    def audit_digest(*, at: str, actor: str, action: str, entity: str,
                     entity_id: int | None, detail: Any, prev: str) -> str:
        """The one digest recipe every audit row is chained with."""
        payload = json.dumps(
            {"at": at, "actor": actor, "action": action, "entity": entity,
             "entity_id": entity_id, "detail": detail, "prev": prev},
            sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def audit(self, *, actor: str, action: str, entity: str,
              entity_id: int | None, detail: dict[str, Any], at: str) -> str:
        """Append one hash-chained audit row; returns the new head hash."""
        actor = require_actor(actor)
        last = self.query_one("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
        prev = str(last["hash"]) if last else GENESIS_HASH
        digest = self.audit_digest(at=at, actor=actor, action=action,
                                   entity=entity, entity_id=entity_id,
                                   detail=detail, prev=prev)
        self.execute(
            "INSERT INTO audit_log(at, actor, action, entity, entity_id, detail,"
            " prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (at, actor, action, entity, entity_id,
             json.dumps(detail, sort_keys=True), prev, digest),
        )
        return digest

    def verify_audit_chain(self) -> tuple[bool, int, str]:
        """Recompute the chain; returns (ok, rows_checked, head_hash)."""
        rows = self.query("SELECT * FROM audit_log ORDER BY id")
        prev = GENESIS_HASH
        for audit_row in rows:
            if audit_row["prev_hash"] != prev:
                return False, int(audit_row["id"]), prev
            digest = self.audit_digest(
                at=str(audit_row["at"]), actor=str(audit_row["actor"]),
                action=str(audit_row["action"]), entity=str(audit_row["entity"]),
                entity_id=audit_row["entity_id"],
                detail=json.loads(str(audit_row["detail"])), prev=prev)
            if digest != audit_row["hash"]:
                return False, int(audit_row["id"]), prev
            prev = digest
        return True, len(rows), prev
