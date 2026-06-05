"""Export, import, backup and restore.

Export is a JSON bundle of spec tables (audit log excluded; it is evidence,
not portable state).  Import runs one savepoint per row inside a single
transaction: a bad row is reported and skipped, good rows land, and the
result is partial -- exit 1 territory, never dressed as full success.
Derived totals in the bundle are never trusted: after the rows land,
every reconcilable derived total is recomputed from its source rows in
the same transaction and the repaired count is reported, so a
hand-edited bundle cannot inject balances.  Snapshot derived fields
with no source rows (see ``reconciliation.UNRECONCILED``) restore as
exported, by design.
Backups are SQLite file copies made through the backup API, chmod 0600,
verified by opening the copy and checking schema + audit chain before the
restore is allowed to replace anything.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from seasonline.errors import InputError, SeasonlineError, StorageError
from seasonline.reconciliation import repair_derived
from seasonline.repository import Repository
from seasonline.specs import all_entities, dependency_order
from seasonline.specs import entity as lookup
from seasonline.store import MIGRATIONS, Store

BUNDLE_FORMAT = "seasonline-bundle/1"

_SNAPSHOT_STATUS = {
    "credit-note": (("applied_cents", ("applied", "void")),),
    "communication": (("recipients", ("sent",)),),
}


def all_tables(repo: Repository) -> dict[str, list[dict[str, Any]]]:
    """Every spec table's rows in id order: the one catalogue scan.

    Read under one snapshot so full and season exports alike cannot
    straddle a concurrent commit.
    """
    with repo.store.read_snapshot():
        return {table_spec.name: repo.store.query(
                    f'SELECT * FROM "{table_spec.table}" ORDER BY id')
                for table_spec in all_entities()}


def export_bundle(repo: Repository, *, exported_at: str) -> dict[str, Any]:
    # One read snapshot: tables cannot straddle a concurrent write.
    with repo.store.read_snapshot():
        return {"format": BUNDLE_FORMAT, "exported_at": exported_at,
            "schema_version": repo.store.schema_version(), "tables": all_tables(repo),}


def bundle_digest(bundle: dict[str, Any]) -> str:
    """SHA-256 of the canonical bundle encoding (sorted keys, compact).

    The digest names the exact exported state: two bundles with the
    same digest carry the same tables, whatever their file formatting.
    """
    canonical = json.dumps(bundle, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def bundle_header(bundle: dict[str, Any]) -> dict[str, Any]:
    """Identity block every bundle view reports: format, export moment,
    schema version and digest, spelled once so manifest, retry and
    archive views cannot disagree about which bundle they judged."""
    return {"format": bundle.get("format"), "exported_at": bundle.get("exported_at"),
            "schema_version": bundle.get("schema_version"), "digest": bundle_digest(bundle)}


def open_backup_readonly(path: Path) -> Store:
    """Open a backup file read-only, or refuse typed.

    Missing file is operator input (``backup_missing``); an unreadable
    one is storage (``backup_unreadable``).  Verification and restore
    share this so the two judgements of the same file cannot diverge.
    """
    if not path.exists():
        raise InputError("backup_missing", f"no backup at {path}")
    try:
        return Store.open_readonly(path)
    except sqlite3.Error as exc:
        raise StorageError("backup_unreadable", f"backup cannot be opened: {exc}") from None


def write_bundle_data(bundle: dict[str, Any], path: Path) -> dict[str, Any]:
    """Write one bundle at 0600 and report its digest and shape.

    Full and season-scoped exports share this so file mode, encoding
    and the reported digest cannot drift between the two verbs.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bundle, indent=2, sort_keys=True), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"path": str(path), "digest": bundle_digest(bundle), "bytes": path.stat().st_size,
        "entities": {name: len(rows) for name, rows in bundle["tables"].items()},
        "rows": sum(len(rows) for rows in bundle["tables"].values()),}


def write_bundle(repo: Repository, path: Path, *, exported_at: str) -> dict[str, Any]:
    return write_bundle_data(export_bundle(repo, exported_at=exported_at), path)


def bundle_tables(bundle: dict[str, Any]) -> dict[str, Any]:
    """The bundle's tables object, or a typed structural refusal.

    One home for the format/tables/unknown-entity shape so import,
    validation, planning and manifest views judge the same bundle the
    same way instead of each re-deriving the structural rules.
    """
    if bundle.get("format") != BUNDLE_FORMAT:
        raise InputError("bundle_format", f"expected format {BUNDLE_FORMAT}")
    tables = bundle.get("tables")
    if not isinstance(tables, dict):
        raise InputError("bundle_tables", "bundle has no tables object")
    unknown_entities = sorted(set(tables) - {spec.name for spec in all_entities()})
    if unknown_entities:
        raise InputError("bundle_unknown_entity", f"unknown entities: {unknown_entities}")
    return tables


def import_bundle(
    repo: Repository, bundle: dict[str, Any], *, actor: str, at: str) -> dict[str, Any]:
    tables = bundle_tables(bundle)
    from seasonline.import_validation import check_bundle_compatibility

    check_bundle_compatibility(bundle.get("schema_version"),
        current_version=MIGRATIONS[-1][0], oldest_supported=1)
    imported: dict[str, int] = {}
    failures: list[dict[str, Any]] = []
    id_map: dict[str, dict[int, int]] = {}
    # Parents before children by ref topology, never alphabetical.
    order = [spec.name for spec in dependency_order()]
    with repo.store.transaction():
        for name in order:
            rows = tables.get(name) or []
            spec = lookup(name)
            writable = {item.name for item in spec.writable_fields()}
            count = 0
            for index, row in enumerate(rows):
                count += _import_row(repo, name, index, row, spec, writable, id_map,
                    failures, actor=actor, at=at)
            imported[name] = count
        repaired = repair_derived(repo, actor=actor, at=at)
    outcome = _classify_import(tables, failures)
    return {"imported": imported, "failures": failures, "partial": bool(failures),
            "derived_repaired": repaired["repaired"], **outcome}


def _classify_import(tables: dict[str, Any], failures: list[dict[str, Any]]) -> dict[str, Any]:
    """Applied/failed classification and the retry set for a partial import.

    Every bundle row is accounted exactly once: applied rows landed,
    failed rows carry their refusal code as the reason, and the retry
    set names precisely the failed (entity, index) pairs an operator
    can fix and re-import without replaying the rows that landed.
    """
    from seasonline.import_validation import classify_outcomes, retry_set

    failed_keys = {(str(f["entity"]), int(f["index"])): str(f.get("error", "failed"))
                   for f in failures}
    entries: list[dict[str, Any]] = []
    for name, rows in tables.items():
        if isinstance(rows, list):
            for index in range(len(rows)):
                reason = failed_keys.get((name, index))
                entries.append({"entity": name, "index": index,
                                "status": "failed" if reason else "applied",
                                **({"reason": reason} if reason else {})})
    classified = classify_outcomes(entries)
    return {"applied_rows": len(classified.applied), "failed_rows": len(classified.failed),
            "complete": classified.complete, "retry": [{"entity": entity, "index": index}
                      for entity, index in retry_set(classified)]}


def _import_row(repo: Repository, name: str, index: int, row: object, spec: Any, writable: set[str],
                id_map: dict[str, dict[int, int]], failures: list[dict[str, Any]], *, actor: str,
                at: str) -> int:
    """Import one bundle row under its savepoint; 1 landed, 0 failed."""
    if not isinstance(row, dict):
        failures.append({"entity": name, "index": index, "error": "row is not an object"})
        return 0
    known = writable | {item.name for item in spec.derived_fields()} | {
        "id", "status", "created_at", "updated_at"}
    unknown = sorted(set(row) - known)
    if unknown:
        failures.append({"entity": name, "index": index, "error": "unknown_field",
                         "message": f"{name} has no field(s): {', '.join(unknown)}"})
        return 0
    payload = {key: value for key, value in row.items() if key in writable}
    for item in spec.fields:
        if item.kind == "ref" and isinstance(payload.get(item.name), int):
            old = payload[item.name]
            payload[item.name] = id_map.get(item.ref, {}).get(old, old)
    status = row.get("status")
    # Snapshot derived values must agree with the row status: a draft
    # credit note cannot already be applied, an unsent communication
    # cannot already have recipients.  Domain verbs set derived
    # before transitioning inside one transaction, so this check
    # belongs at the import boundary, not in set_derived.
    for field, allowed in _SNAPSHOT_STATUS.get(name, ()):
        value = row.get(field)
        if isinstance(value, int) and value > 0 and status not in allowed:
            failures.append({"entity": name, "index": index,
                "error": "snapshot_status_mismatch",
                "message": f"{name}.{field}={value} with status {status!r}"})
            return 0
    try:
        with repo.store.savepoint(f"import_{name.replace('-', '_')}_{index}"):
            created = repo.create(name, payload, actor=actor, at=at,
                status=str(status) if status else None)
            # A NULL derived snapshot is the column default, not a
            # value to restore; skipping it keeps set_derived strict.
            derived = {item.name: row[item.name]
                       for item in spec.derived_fields()
                       if row.get(item.name) is not None}
            if derived:
                repo.set_derived(name, int(created["id"]), derived, at=at)
            if isinstance(row.get("id"), int):
                id_map.setdefault(name, {})[int(row["id"])] = int(created["id"])
    except SeasonlineError as exc:
        failures.append({"entity": name, "index": index, "error": exc.code, "message": exc.message})
        return 0
    except sqlite3.Error as exc:
        # A storage-level failure (e.g. an unbindable derived value)
        # rolled back to the savepoint like any refused row: account it
        # as a failed row so the import stays partial with a retry entry
        # instead of escaping and losing the whole accounting.
        failures.append({"entity": name, "index": index,
                         "error": "row_storage_error", "message": str(exc)})
        return 0
    return 1


def read_bundle(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise InputError("bundle_missing", f"no bundle at {path}") from None
    except json.JSONDecodeError as exc:
        raise InputError("bundle_json", f"bundle is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise InputError("bundle_format", "bundle root must be an object")
    return data


def backup_database(store: Store, destination: Path) -> dict[str, Any]:
    store.backup_to(destination)
    os.chmod(destination, 0o600)
    verified = verify_backup(destination)
    return {"path": str(destination), "bytes": destination.stat().st_size, **verified}


def backup_legs(store: Store) -> dict[str, Any]:
    """Every structural leg a backup must pass, judged in one place.

    Inspection, verification and restore share this so a file one verb
    calls sound cannot be refused -- or worse, restored -- by another
    judging fewer legs.
    """
    present = {str(row["name"]) for row in store.query(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    expected = {spec.table for spec in all_entities()} | {"audit_log", "schema_meta"}
    missing = sorted(expected - present)
    integrity = [str(row["integrity_check"])
                 for row in store.query("PRAGMA integrity_check")]
    fk_violations = store.query("PRAGMA foreign_key_check")
    audit_ok, audit_rows, audit_head = (False, 0, "")
    if "audit_log" in present:
        audit_ok, audit_rows, audit_head = store.verify_audit_chain()
    schema = store.schema_version() if "schema_meta" in present else 0
    legs = {"audit_chain": audit_ok, "integrity": integrity == ["ok"],
            "foreign_keys": not fk_violations, "tables_present": not missing,
            "schema_supported": 1 <= schema <= MIGRATIONS[-1][0]}
    return {"legs": legs, "ok": all(legs.values()),
            "failed_legs": sorted(n for n, passed in legs.items() if not passed),
            "schema_version": schema, "audit_ok": audit_ok,
            "audit_rows": audit_rows, "audit_head": audit_head,
            "integrity": integrity, "foreign_key_violations": len(fk_violations),
            "missing_tables": missing, "present_tables": present}


def verify_backup(path: Path) -> dict[str, Any]:
    with open_backup_readonly(path) as store:
        judged = backup_legs(store)
    judged.pop("present_tables")
    return judged


def restore_database(source: Path, destination: Path) -> dict[str, Any]:
    """Verify first, then replace; a broken backup never overwrites live data."""
    verified = verify_backup(source)
    if not verified["audit_ok"]:
        raise StorageError("backup_audit_broken",
                           "backup audit chain does not verify; refusing restore")
    if not verified["ok"]:
        raise StorageError("backup_invalid",
            f"backup fails {', '.join(verified['failed_legs'])}; refusing restore")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(str(source))
    dest_conn = sqlite3.connect(str(destination))
    try:
        source_conn.backup(dest_conn)
    finally:
        source_conn.close()
        dest_conn.close()
    os.chmod(destination, 0o600)
    return {"restored_to": str(destination), **verified}
