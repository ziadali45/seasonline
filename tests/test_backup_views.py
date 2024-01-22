"""Backup inspection: read-only verification legs, tamper detection."""

import hashlib
from pathlib import Path

from seasonline import backup_views, portability
from seasonline.errors import InputError, StorageError
from seasonline.repository import Repository
from seasonline.store import Store
from tests.factories import refused


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_inspect_clean_backup(repo: Repository, store: Store,
                              tmp_path: Path, demo: dict) -> None:
    clean_backup = tmp_path / "clean.db"
    portability.backup_database(store, clean_backup)
    before = _digest(clean_backup)
    report = backup_views.inspect_backup(clean_backup)
    assert report["ok"] is True and report["failed_legs"] == []
    assert report["entities"]["team"] == 4 and report["rows"] > 40
    assert report["audit_ok"] is True and report["integrity"] == ["ok"]
    assert report["missing_tables"] == [] and report["mode"] == "0o600"
    assert _digest(clean_backup) == before  # verification never mutates evidence


def test_inspect_tampered_audit_fails_one_leg(repo: Repository, store: Store,
                                              tmp_path: Path,
                                              demo: dict) -> None:
    tampered_backup = tmp_path / "tampered.db"
    portability.backup_database(store, tampered_backup)
    with Store.open(tampered_backup) as tamper:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 1")
    report = backup_views.inspect_backup(tampered_backup)
    assert report["ok"] is False
    assert report["failed_legs"] == ["audit_chain"]
    assert report["legs"]["integrity"] is True


def test_inspect_missing_and_unreadable(tmp_path: Path) -> None:
    with refused("backup_missing", InputError):
        backup_views.inspect_backup(tmp_path / "nope.db")
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database at all")
    with refused("backup_unreadable", StorageError):
        backup_views.inspect_backup(junk)


def test_restore_proof_ancestor_and_loss(repo: Repository, store: Store,
                                         tmp_path: Path, demo: dict) -> None:
    ancestor_backup = tmp_path / "ancestor.db"
    portability.backup_database(store, ancestor_backup)
    proof = backup_views.restore_proof(repo, ancestor_backup)
    assert proof["backup_ok"] is True and proof["restore_safe"] is True
    assert proof["same_head"] is True and proof["rows_lost"] == 0
    repo.create("venue", {"name": "New Arena", "city": "Example City",
                          "pitches": 1}, actor="sec",
                at="2026-09-01T09:00:00Z")
    later = backup_views.restore_proof(repo, ancestor_backup)
    assert later["backup_head_in_live_chain"] is True
    assert later["same_head"] is False
    assert later["would_lose"] == {"venue": 1} and later["rows_lost"] == 1
    assert later["live_audit_rows"] == later["backup_audit_rows"] + 1


def test_compare_identical_backups(repo: Repository, store: Store,
                                   tmp_path: Path, demo: dict) -> None:
    first = tmp_path / "first.db"
    second = tmp_path / "second.db"
    portability.backup_database(store, first)
    portability.backup_database(store, second)
    compared = backup_views.compare_backups(first, second)
    assert compared["relationship"] == "identical_head"
    assert compared["entity_deltas"] == {} and compared["rows_delta"] == 0
    assert compared["audit_rows_delta"] == 0 and compared["both_ok"] is True


def test_compare_ancestor_backup(repo: Repository, store: Store,
                                 tmp_path: Path, demo: dict) -> None:
    older = tmp_path / "older.db"
    newer = tmp_path / "newer.db"
    portability.backup_database(store, older)
    repo.create("venue", {"name": "Later Arena", "city": "Example City",
                          "pitches": 1}, actor="sec",
                at="2026-08-02T09:00:00Z")
    portability.backup_database(store, newer)
    compared = backup_views.compare_backups(older, newer)
    assert compared["relationship"] == "left_ancestor_of_right"
    assert compared["entity_deltas"] == {"venue": 1}
    assert compared["rows_delta"] == 1
    assert compared["audit_rows_delta"] == 1
    reversed_compare = backup_views.compare_backups(newer, older)
    assert reversed_compare["relationship"] == "right_ancestor_of_left"
    assert reversed_compare["entity_deltas"] == {"venue": -1}


def test_restore_readiness_ready_ancestor(repo: Repository, store: Store,
                                          tmp_path: Path, demo: dict) -> None:
    ready_backup = tmp_path / "ready.db"
    portability.backup_database(store, ready_backup)
    restore_ready = backup_views.restore_readiness(repo, ready_backup)
    assert restore_ready["ready"] is True and restore_ready["blockers"] == []
    assert restore_ready["same_head"] is True
    assert restore_ready["rows_lost"] == 0 and restore_ready["rows_gained"] == 0


def test_restore_readiness_blocked_tampered(repo: Repository, store: Store,
                                            tmp_path: Path, demo: dict) -> None:
    blocked_backup = tmp_path / "blocked.db"
    portability.backup_database(store, blocked_backup)
    with Store.open(blocked_backup) as tamper:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 1")
    restore_blocked = backup_views.restore_readiness(repo, blocked_backup)
    assert restore_blocked["ready"] is False
    assert restore_blocked["backup_ok"] is False
    assert restore_blocked["blockers"][0].startswith("backup_legs_failed:")


def test_bundle_header_is_the_one_identity_block(repo: Repository,
                                                  demo: dict) -> None:
    bundle = portability.export_bundle(repo, exported_at="2026-09-03T08:00:00Z")
    header = portability.bundle_header(bundle)
    assert header["format"] == "seasonline-bundle/1"
    assert header["exported_at"] == "2026-09-03T08:00:00Z"
    assert header["schema_version"] == repo.store.schema_version()
    assert header["digest"] == portability.bundle_digest(bundle)
    assert len(header["digest"]) == 64
    sparse = portability.bundle_header({"tables": {}})
    assert sparse["format"] is None and sparse["exported_at"] is None
    assert sparse["schema_version"] is None


def test_open_backup_readonly_refusals_match_verify(tmp_path: Path) -> None:
    missing = tmp_path / "absent-zz.db"
    with refused("backup_missing", InputError, "absent-zz.db"):
        portability.open_backup_readonly(missing)
    with refused("backup_missing", InputError, "absent-zz.db"):
        portability.verify_backup(missing)
    junk = tmp_path / "junk-zz.db"
    junk.write_bytes(b"definitely not sqlite")
    with refused("backup_unreadable", StorageError):
        backup_views.inspect_backup(junk)
