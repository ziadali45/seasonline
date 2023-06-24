import os
import stat
from pathlib import Path

import pytest

from seasonline import portability, seed
from seasonline.errors import InputError, StorageError
from seasonline.repository import Repository
from seasonline.store import Store
from tests.factories import ACTOR, AT


def test_export_import_round_trip(repo: Repository, tmp_path: Path) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    bundle_path = tmp_path / "bundle.json"
    written = portability.write_bundle(
        repo, bundle_path, exported_at="2026-09-30T00:00:00Z"
    )
    assert written["entities"]["team"] == 4
    assert written["entities"]["fixture"] == 6
    assert stat.S_IMODE(os.stat(bundle_path).st_mode) == 0o600

    target_store = Store.open(tmp_path / "imported.db")
    try:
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
    finally:
        target_store.close()


def test_import_partial_failure_reported(repo: Repository, tmp_path: Path) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    bundle = portability.export_bundle(repo, exported_at=AT)
    bundle["tables"]["team"].append({
        "id": 99, "division_id": 4242, "name": "Ghost Town",
        "short_name": "GHO", "status": "active",
    })
    target_store = Store.open(tmp_path / "partial.db")
    try:
        target = Repository(target_store)
        outcome = portability.import_bundle(target, bundle, actor=ACTOR, at=AT)
        assert outcome["partial"] is True
        assert len(outcome["failures"]) == 1
        assert outcome["failures"][0]["entity"] == "team"
        assert target.count("team") == 4  # good rows still landed
    finally:
        target_store.close()


def test_import_refuses_bad_bundle(repo: Repository, tmp_path: Path) -> None:
    with pytest.raises(InputError) as caught:
        portability.import_bundle(repo, {"format": "other/9"}, actor=ACTOR, at=AT)
    assert caught.value.code == "bundle_format"
    with pytest.raises(InputError) as caught:
        portability.read_bundle(tmp_path / "missing.json")
    assert caught.value.code == "bundle_missing"
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(InputError) as caught:
        portability.read_bundle(bad)
    assert caught.value.code == "bundle_json"


def test_backup_verify_restore(
    repo: Repository, store: Store, tmp_path: Path
) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    backup = tmp_path / "backup.db"
    outcome = portability.backup_database(store, backup)
    assert outcome["audit_ok"] is True
    assert outcome["audit_rows"] > 0
    assert stat.S_IMODE(os.stat(backup).st_mode) == 0o600
    restored = tmp_path / "restored.db"
    result = portability.restore_database(backup, restored)
    assert result["audit_ok"] is True
    assert stat.S_IMODE(os.stat(restored).st_mode) == 0o600
    check = Store.open(restored)
    try:
        assert Repository(check).count("team") == 4
    finally:
        check.close()


def test_restore_refuses_broken_audit(
    repo: Repository, store: Store, tmp_path: Path
) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    backup = tmp_path / "tampered.db"
    portability.backup_database(store, backup)
    tamper = Store.open(backup)
    try:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 1")
    finally:
        tamper.close()
    verified = portability.verify_backup(backup)
    assert verified["audit_ok"] is False
    with pytest.raises(StorageError) as caught:
        portability.restore_database(backup, tmp_path / "live.db")
    assert caught.value.code == "backup_audit_broken"
    assert not (tmp_path / "live.db").exists()
