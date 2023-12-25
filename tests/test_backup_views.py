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
    backup = tmp_path / "clean.db"
    portability.backup_database(store, backup)
    before = _digest(backup)
    report = backup_views.inspect_backup(backup)
    assert report["ok"] is True and report["failed_legs"] == []
    assert report["entities"]["team"] == 4 and report["rows"] > 40
    assert report["audit_ok"] is True and report["integrity"] == ["ok"]
    assert report["missing_tables"] == [] and report["mode"] == "0o600"
    assert _digest(backup) == before  # verification never mutates evidence


def test_inspect_tampered_audit_fails_one_leg(repo: Repository, store: Store,
                                              tmp_path: Path,
                                              demo: dict) -> None:
    backup = tmp_path / "tampered.db"
    portability.backup_database(store, backup)
    with Store.open(backup) as tamper:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 1")
    report = backup_views.inspect_backup(backup)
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
    backup = tmp_path / "ancestor.db"
    portability.backup_database(store, backup)
    proof = backup_views.restore_proof(repo, backup)
    assert proof["backup_ok"] is True and proof["restore_safe"] is True
    assert proof["same_head"] is True and proof["rows_lost"] == 0
    repo.create("venue", {"name": "New Arena", "city": "Example City",
                          "pitches": 1}, actor="sec",
                at="2026-09-01T09:00:00Z")
    later = backup_views.restore_proof(repo, backup)
    assert later["backup_head_in_live_chain"] is True
    assert later["same_head"] is False
    assert later["would_lose"] == {"venue": 1} and later["rows_lost"] == 1
    assert later["live_audit_rows"] == later["backup_audit_rows"] + 1
