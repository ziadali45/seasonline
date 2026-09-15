import os
import stat
from pathlib import Path

from seasonline import portability
from seasonline.errors import InputError, StorageError
from seasonline.repository import Repository
from seasonline.store import Store
from tests.factories import ACTOR, AT, refused


def test_export_import_round_trip(repo: Repository, tmp_path: Path, demo: dict) -> None:
    bundle_path = tmp_path / "bundle.json"
    written = portability.write_bundle(
        repo, bundle_path, exported_at="2026-09-30T00:00:00Z"
    )
    assert written["entities"]["team"] == 4
    assert written["entities"]["fixture"] == 6
    assert stat.S_IMODE(os.stat(bundle_path).st_mode) == 0o600

    with Store.open(tmp_path / "imported.db") as target_store:
        target = Repository(target_store)
        bundle = portability.read_bundle(bundle_path)
        outcome = portability.import_bundle(target, bundle, actor=ACTOR, at=AT)
        assert outcome["partial"] is False
        assert outcome["failures"] == []
        assert target.count("team") == 4
        assert target.count("fixture") == 6
        assert target.count("registration") == 24
        fixture = target.get("fixture", 1)
        assert fixture["status"] == "played"
        assert fixture["home_score"] == 2  # derived value restored


def test_import_recomputes_tampered_derived_totals(
        repo: Repository, tmp_path: Path, demo: dict) -> None:
    tamper_bundle = portability.export_bundle(repo, exported_at=AT)
    honest_team = dict(tamper_bundle["tables"]["team"][0])
    honest_fixture = dict(tamper_bundle["tables"]["fixture"][0])
    tamper_bundle["tables"]["team"][0]["registered_players"] = 999
    tamper_bundle["tables"]["team"][0]["points"] = 999
    tamper_bundle["tables"]["fixture"][0]["home_score"] = 99
    with Store.open(tmp_path / "tampered.db") as tamper_store:
        tamper_target = Repository(tamper_store)
        tamper_outcome = portability.import_bundle(
            tamper_target, tamper_bundle, actor=ACTOR, at=AT)
        assert tamper_outcome["partial"] is False
        assert tamper_outcome["derived_repaired"] >= 3
        imported_team = tamper_target.get("team", int(honest_team["id"]))
        assert imported_team["registered_players"] == honest_team["registered_players"]
        # Stored points were a stale snapshot; recomputation, not the
        # injected 999, is what lands.
        assert imported_team["points"] != 999
        imported_fixture = tamper_target.get("fixture", int(honest_fixture["id"]))
        assert imported_fixture["home_score"] == honest_fixture["home_score"]


def test_import_partial_failure_reported(repo: Repository, tmp_path: Path, demo: dict) -> None:
    bundle = portability.export_bundle(repo, exported_at=AT)
    bundle["tables"]["team"].append({
        "id": 99, "division_id": 4242, "name": "Ghost Town",
        "short_name": "GHO", "status": "active",})
    with Store.open(tmp_path / "partial.db") as target_store:
        target = Repository(target_store)
        outcome = portability.import_bundle(target, bundle, actor=ACTOR, at=AT)
        assert outcome["partial"] is True
        assert len(outcome["failures"]) == 1
        assert outcome["failures"][0]["entity"] == "team"
        assert target.count("team") == 4  # good rows still landed


def test_import_refuses_bad_bundle(repo: Repository, tmp_path: Path) -> None:
    with refused("bundle_format", InputError):
        portability.import_bundle(repo, {"format": "other/9"}, actor=ACTOR, at=AT)
    with refused("bundle_missing", InputError):
        portability.read_bundle(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with refused("bundle_json", InputError):
        portability.read_bundle(bad)


def test_backup_verify_restore(repo: Repository, store: Store, tmp_path: Path, demo: dict,) -> None:
    backup = tmp_path / "backup.db"
    outcome = portability.backup_database(store, backup)
    assert outcome["audit_ok"] is True
    assert outcome["audit_rows"] > 0
    assert stat.S_IMODE(os.stat(backup).st_mode) == 0o600
    restored = tmp_path / "restored.db"
    result = portability.restore_database(backup, restored)
    assert result["audit_ok"] is True
    assert stat.S_IMODE(os.stat(restored).st_mode) == 0o600
    with Store.open(restored) as check:
        assert Repository(check).count("team") == 4


def test_restore_refuses_broken_audit(
    repo: Repository, store: Store, tmp_path: Path,
    demo: dict,) -> None:
    backup = tmp_path / "tampered.db"
    portability.backup_database(store, backup)
    with Store.open(backup) as tamper:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 1")
    verified = portability.verify_backup(backup)
    assert verified["audit_ok"] is False
    with refused("backup_audit_broken", StorageError):
        portability.restore_database(backup, tmp_path / "live.db")
    assert not (tmp_path / "live.db").exists()


def test_import_sqlite_row_failure_is_partial_not_escaped(
        repo: Repository, tmp_path: Path, demo: dict) -> None:
    storage_bundle = portability.export_bundle(repo, exported_at=AT)
    # A non-integer derived value is refused typed by set_derived
    # validation before it can reach SQLite.
    storage_bundle["tables"]["team"][0]["registered_players"] = ["many"]
    with Store.open(tmp_path / "storage-row.db") as storage_store:
        storage_target = Repository(storage_store)
        storage_outcome = portability.import_bundle(
            storage_target, storage_bundle, actor=ACTOR, at=AT)
        assert storage_outcome["partial"] is True
        assert storage_outcome["complete"] is False
        assert [(row["entity"], row["index"], row["error"])
                for row in storage_outcome["failures"]] == [("team", 0, "field_int")]
        assert {"entity": "team", "index": 0} in storage_outcome["retry"]
        assert storage_outcome["failed_rows"] == 1
        assert storage_target.count("team") == 3  # rolled-back row absent, rest landed


def test_restore_refuses_structurally_invalid_backup(tmp_path: Path) -> None:
    import sqlite3 as _sqlite3

    crafted = tmp_path / "crafted.db"
    conn = _sqlite3.connect(str(crafted))
    conn.execute("CREATE TABLE audit_log (id INTEGER PRIMARY KEY, at TEXT,"
                 " actor TEXT, action TEXT, entity TEXT, entity_id INTEGER,"
                 " detail TEXT, prev_hash TEXT, hash TEXT)")
    conn.execute("CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '999')")
    conn.commit()
    conn.close()
    with refused("backup_invalid", StorageError):
        portability.restore_database(crafted, tmp_path / "live.db")
    assert not (tmp_path / "live.db").exists()


def test_import_unknown_field_and_negative_snapshot_fail_rows(
        repo: Repository, tmp_path: Path, demo: dict) -> None:
    bundle = portability.export_bundle(repo, exported_at=AT)
    bundle["tables"]["team"][0]["smuggled"] = 1
    if bundle["tables"].get("credit-note"):
        bundle["tables"]["credit-note"][0]["applied_cents"] = -5
    with Store.open(tmp_path / "unknown.db") as target_store:
        target = Repository(target_store)
        outcome = portability.import_bundle(target, bundle, actor=ACTOR, at=AT)
        assert outcome["partial"] is True
        codes = {(row["entity"], row["error"]) for row in outcome["failures"]}
        assert ("team", "unknown_field") in codes
        assert target.count("team") == 3


def test_set_derived_validates_type_range_and_row(repo: Repository, demo: dict) -> None:
    team_id = int(repo.list_rows("team")[0]["id"])
    with refused("field_int", InputError):
        repo.set_derived("team", team_id, {"points": "many"}, at=AT)
    with refused("field_range", InputError):
        repo.set_derived("team", team_id, {"registered_players": -1}, at=AT)
    with refused("not_found"):
        repo.set_derived("team", 424242, {"points": 3}, at=AT)


def test_import_future_schema_refused(repo: Repository, demo: dict) -> None:
    future = portability.export_bundle(repo, exported_at=AT)
    future["schema_version"] = 999
    with refused("bundle_version_future", InputError):
        portability.import_bundle(repo, future, actor=ACTOR, at=AT)


def test_set_derived_caps_and_strict_types(repo: Repository, demo: dict) -> None:
    payment = repo.create("payment", {"received_on": "2026-09-01",
        "amount_cents": 100}, actor=ACTOR, at=AT)
    payment_id = int(payment["id"])
    with refused("field_range", InputError):
        repo.set_derived("payment", payment_id, {"unallocated_cents": 101}, at=AT)
    for bad in ("5", 1.5, True, None, 2**63):
        with refused("field_int", InputError):
            repo.set_derived("payment", payment_id, {"unallocated_cents": bad}, at=AT)


def test_import_snapshot_status_mismatch_fails_row(
        repo: Repository, tmp_path: Path, demo: dict) -> None:
    repo.create("communication", {"audience": "all-teams",
        "subject": "Season start", "body": "Fixtures are published."},
        actor=ACTOR, at=AT, status="draft")
    bundle = portability.export_bundle(repo, exported_at=AT)
    rows = bundle["tables"].get("communication") or []
    assert rows
    rows[0]["status"] = "draft"
    rows[0]["recipients"] = 5
    with Store.open(tmp_path / "mismatch.db") as target_store:
        target = Repository(target_store)
        outcome = portability.import_bundle(target, bundle, actor=ACTOR, at=AT)
        codes = {(row["entity"], row["error"]) for row in outcome["failures"]}
        assert ("communication", "snapshot_status_mismatch") in codes
