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
from seasonline.repository import Repository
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


def restore_proof(repo: Repository, path: Path) -> dict[str, Any]:
    """What restoring ``path`` over the live store would gain and lose.

    The backup must pass every inspection leg; beyond that, the proof
    compares row counts entity by entity and locates the backup's
    audit head inside the live chain, so an operator can see whether
    the backup is an ancestor of live history (a rollback) or a
    divergent history (a different database entirely) before the
    admin restore verb replaces anything.
    """
    report = inspect_backup(path)
    live_counts = {spec.name: repo.count(spec.name) for spec in all_entities()}
    deltas = {name: live_counts[name] - report["entities"].get(name, 0)
              for name in live_counts}
    head = report["audit_head"]
    ancestor = bool(head) and repo.store.scalar_int(
        "SELECT COUNT(*) FROM audit_log WHERE hash = ?", (head,)) > 0
    live_ok, live_rows, live_head = repo.store.verify_audit_chain()
    return {"path": str(path), "backup_ok": report["ok"],
            "failed_legs": report["failed_legs"],
            "schema_version": report["schema_version"],
            "live_schema_version": repo.store.schema_version(),
            "backup_audit_rows": report["audit_rows"],
            "live_audit_rows": live_rows, "live_audit_ok": live_ok,
            "backup_head_in_live_chain": ancestor,
            "same_head": head == live_head,
            "would_lose": {name: delta for name, delta in deltas.items()
                           if delta > 0},
            "would_gain": {name: -delta for name, delta in deltas.items()
                           if delta < 0},
            "rows_lost": sum(delta for delta in deltas.values() if delta > 0),
            "rows_gained": sum(-delta for delta in deltas.values() if delta < 0),
            "restore_safe": report["ok"] and ancestor}


def _audit_hashes(path: Path) -> set[str]:
    """Every audit hash in a backup, read-only; empty when no log."""
    with _open_backup(path) as store:
        present = {str(row["name"]) for row in store.query(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "audit_log" not in present:
            return set()
        return {str(row["hash"]) for row in store.query(
            "SELECT hash FROM audit_log")}


def _backup_summary(report: dict[str, Any]) -> dict[str, Any]:
    return {"path": report["path"], "ok": report["ok"],
            "failed_legs": report["failed_legs"],
            "schema_version": report["schema_version"],
            "audit_rows": report["audit_rows"],
            "audit_head": report["audit_head"],
            "rows": report["rows"], "bytes": report["bytes"]}


def compare_backups(left: Path, right: Path) -> dict[str, Any]:
    """Two backups compared: counts, audit ancestry, verification legs.

    Entity deltas are right minus left.  Ancestry is judged by audit
    heads: a head present in the other chain makes that backup an
    ancestor of the other (a rollback point), equal heads are the
    same history point, and neither head in the other chain means
    divergent histories that no restore should silently merge.
    """
    left_report = inspect_backup(left)
    right_report = inspect_backup(right)
    deltas = {name: right_report["entities"].get(name, 0)
              - left_report["entities"].get(name, 0)
              for name in sorted({*left_report["entities"],
                                  *right_report["entities"]})}
    left_in_right = bool(left_report["audit_head"]) and \
        left_report["audit_head"] in _audit_hashes(right)
    right_in_left = bool(right_report["audit_head"]) and \
        right_report["audit_head"] in _audit_hashes(left)
    if left_report["audit_head"] == right_report["audit_head"] \
            and left_report["audit_head"]:
        relationship = "identical_head"
    elif left_in_right and not right_in_left:
        relationship = "left_ancestor_of_right"
    elif right_in_left and not left_in_right:
        relationship = "right_ancestor_of_left"
    elif left_report["audit_head"] and right_report["audit_head"]:
        relationship = "divergent"
    else:
        relationship = "unknown"
    return {"left": _backup_summary(left_report),
            "right": _backup_summary(right_report),
            "entity_deltas": {name: delta for name, delta in deltas.items()
                              if delta},
            "rows_delta": right_report["rows"] - left_report["rows"],
            "audit_rows_delta": (right_report["audit_rows"]
                                 - left_report["audit_rows"]),
            "left_head_in_right": left_in_right,
            "right_head_in_left": right_in_left,
            "relationship": relationship,
            "both_ok": left_report["ok"] and right_report["ok"]}


def restore_readiness(repo: Repository, path: Path) -> dict[str, Any]:
    """One readiness verdict for restoring a backup over the live store.

    Composes the inspection legs and the restore proof into named
    blockers: a backup that fails a leg, or whose audit head is not
    in the live chain (divergent history), is not ready; a verified
    ancestor is ready with its rollback cost stated in rows lost and
    gained.  Library view for embedding; the admin ``restore`` verb
    remains the only write.
    """
    inspection = inspect_backup(path)
    proof = restore_proof(repo, path)
    blockers: list[str] = []
    if not inspection["ok"]:
        blockers.append("backup_legs_failed:" + ",".join(inspection["failed_legs"]))
    if not proof["backup_head_in_live_chain"]:
        blockers.append("audit_head_not_in_live_chain")
    if not proof["live_audit_ok"]:
        blockers.append("live_audit_chain_broken")
    return {"path": str(path), "ready": not blockers, "blockers": blockers,
            "backup_ok": inspection["ok"],
            "failed_legs": inspection["failed_legs"],
            "same_head": proof["same_head"],
            "backup_head_in_live_chain": proof["backup_head_in_live_chain"],
            "rows_lost": proof["rows_lost"], "rows_gained": proof["rows_gained"],
            "would_lose": proof["would_lose"], "would_gain": proof["would_gain"],
            "backup_audit_rows": proof["backup_audit_rows"],
            "live_audit_rows": proof["live_audit_rows"]}
