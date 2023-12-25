"""Backup inspection: verify a backup file without touching it.

Verification opens the file read-only (see ``Store.open_readonly``) and
judges four independent things: the audit hash chain recomputes, SQLite
integrity and foreign-key checks pass, every spec table is present,
and the schema version is one this build understands.  A backup that
fails any leg is reported with that leg named, never as a bare false.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from seasonline.errors import InputError, StorageError
from seasonline.specs import all_entities
from seasonline.store import MIGRATIONS, Store


def _open_backup(path: Path) -> Store:
    if not path.exists():
        raise InputError("backup_missing", f"no backup at {path}")
    try:
        return Store.open_readonly(path)
    except sqlite3.Error as exc:
        raise StorageError("backup_unreadable",
                           f"backup cannot be opened: {exc}") from None


def inspect_backup(path: Path) -> dict[str, Any]:
    """Full verification report for one backup file, read-only."""
    try:
        return _inspect_open(path)
    except sqlite3.Error as exc:
        raise StorageError("backup_unreadable",
                           f"backup cannot be read: {exc}") from None


def _inspect_open(path: Path) -> dict[str, Any]:
    with _open_backup(path) as store:
        present = {str(row["name"]) for row in store.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        expected = {spec.table for spec in all_entities()} | {
            "audit_log", "schema_meta"}
        missing = sorted(expected - present)
        extra = sorted(present - expected - {"sqlite_sequence"})
        integrity = [str(row["integrity_check"]) for row in store.query(
            "PRAGMA integrity_check")]
        fk_violations = store.query("PRAGMA foreign_key_check")
        counts = _table_counts(store, present)
        audit_ok, audit_rows, audit_head = (False, 0, "")
        if "audit_log" in present:
            audit_ok, audit_rows, audit_head = store.verify_audit_chain()
        schema = store.schema_version() if "schema_meta" in present else 0
    legs = {"audit_chain": audit_ok,
            "integrity": integrity == ["ok"],
            "foreign_keys": not fk_violations,
            "tables_present": not missing,
            "schema_supported": 1 <= schema <= MIGRATIONS[-1][0]}
    return {"path": str(path), "bytes": path.stat().st_size,
            "mode": oct(path.stat().st_mode & 0o777),
            "ok": all(legs.values()), "legs": legs,
            "failed_legs": sorted(name for name, passed in legs.items()
                                  if not passed),
            "schema_version": schema,
            "audit_ok": audit_ok, "audit_rows": audit_rows,
            "audit_head": audit_head, "integrity": integrity,
            "foreign_key_violations": len(fk_violations),
            "missing_tables": missing, "extra_tables": extra,
            "entities": counts, "rows": sum(counts.values())}


def _table_counts(store: Store, present: set[str]) -> dict[str, int]:
    """Row counts per spec table present, one UNION ALL scan."""
    parts = [(f"SELECT '{spec.name}' AS entity, COUNT(*) AS rows"
              f' FROM "{spec.table}"', ())
             for spec in all_entities() if spec.table in present]
    return {str(row["entity"]): int(str(row["rows"]))
            for row in store.union_rows(parts)}
