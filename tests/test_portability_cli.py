"""CLI surface for bundle, backup, audit, integrity and season verbs."""

import json
from pathlib import Path

import pytest

from tests.factories import cli_fails, cli_json, cli_ok

Capsys = pytest.CaptureFixture[str]


def _exported(capsys: Capsys, demo_db: str, tmp_path: Path) -> Path:
    target = tmp_path / "bundle.json"
    written = cli_json(capsys, demo_db, "export", "--path", str(target))
    assert written["rows"] > 50 and len(written["digest"]) == 64
    return target


def test_bundle_verbs_on_demo(demo_db: str, tmp_path: Path, capsys: Capsys) -> None:
    bundle_path = _exported(capsys, demo_db, tmp_path)
    validated = cli_json(capsys, demo_db, "bundle", "validate", "--path", str(bundle_path))
    assert validated["ok"] is True and validated["problem_count"] == 0
    planned = cli_json(capsys, demo_db, "bundle", "plan", "--path", str(bundle_path))
    assert planned["total_rows"] == validated["rows"]
    manifest = cli_json(capsys, demo_db, "bundle", "manifest", "--path", str(bundle_path))
    assert manifest["entities"]["team"]["rows"] == 4
    page = cli_json(capsys, demo_db, "bundle", "page", "--entity", "team",
                    "--limit", "2", "--offset", "2")
    assert page["total"] == 4 and page["returned"] == 2 and page["has_more"] is False
    compared = cli_json(capsys, demo_db, "bundle", "compare", "--left", str(bundle_path),
                        "--right", str(bundle_path))
    assert compared["identical"] is True


def test_bundle_dry_run_and_invalid_exit(demo_db: str, tmp_path: Path, capsys: Capsys) -> None:
    bundle_path = _exported(capsys, demo_db, tmp_path)
    empty_db = str(tmp_path / "empty.db")
    cli_ok(capsys, empty_db, "init")
    outcome = cli_json(capsys, empty_db, "bundle", "dry-run", "--path", str(bundle_path))
    assert outcome["complete"] is True and outcome["failed_rows"] == 0
    partial = cli_fails(capsys, demo_db, 1, "bundle", "dry-run", "--path", str(bundle_path))
    assert "import_partial" in partial
    payload = json.loads(bundle_path.read_text(encoding="utf-8"))
    payload["tables"]["team"][0]["division_id"] = 9999
    bundle_path.write_text(json.dumps(payload), encoding="utf-8")
    err = cli_fails(capsys, demo_db, 1, "bundle", "validate", "--path", str(bundle_path))
    assert "bundle_invalid" in err
    missing = cli_fails(capsys, demo_db, 2, "bundle", "validate",
                        "--path", str(tmp_path / "absent.json"))
    assert "bundle_missing" in missing


def test_backup_and_season_verbs(demo_db: str, tmp_path: Path, capsys: Capsys) -> None:
    backup_path = tmp_path / "backup.db"
    cli_ok(capsys, demo_db, "backup", "--path", str(backup_path))
    verified = cli_json(capsys, demo_db, "backup-verify", "--path", str(backup_path))
    assert verified["ok"] is True and verified["audit_ok"] is True
    proof = cli_json(capsys, demo_db, "backup-restore-proof", "--path", str(backup_path))
    assert proof["restore_safe"] is True and proof["same_head"] is True
    archive = tmp_path / "season.json"
    exported = cli_json(capsys, demo_db, "season", "export", "--season-id", "1",
                        "--path", str(archive))
    assert exported["scope"]["counts"]["team"] == 4
    judged = cli_json(capsys, demo_db, "season", "verify-bundle", "--season-id", "1",
                      "--path", str(archive))
    assert judged["ok"] is True and judged["missing"] == {}


def test_audit_and_integrity_verbs(demo_db: str, capsys: Capsys) -> None:
    trail = cli_json(capsys, demo_db, "audit", "trail", "--burst-threshold", "10000")
    assert trail["clean"] is True and trail["chain"]["ok"] is True
    segment = cli_json(capsys, demo_db, "audit", "segment", "--from-id", "1", "--to-id", "10")
    assert segment["ok"] is True and segment["rows"] == 10
    history = cli_json(capsys, demo_db, "audit", "entity", "--entity", "team", "--entity-id", "1")
    assert history["exists"] is True and history["continuous"] is True
    proof = cli_json(capsys, demo_db, "integrity", "proof", "--check", "fixture-self-play")
    assert proof["clean"] is True and proof["check_count"] == 1
    repair = cli_json(capsys, demo_db, "integrity", "repair-proof")
    assert repair["drift_rows"] > 0 and repair["clean"] is False
    err = cli_fails(capsys, demo_db, 2, "integrity", "proof", "--check", "no-such-check")
    assert "integrity_check_unknown" in err


def test_supervisor_gates_refuse_operator(demo_db: str, tmp_path: Path, capsys: Capsys) -> None:
    for args in (("export", "--path", str(tmp_path / "x.json")),
                 ("season", "export", "--season-id", "1", "--path", str(tmp_path / "y.json")),
                 ("integrity", "repair-proof"),
                 ("backup-verify", "--path", str(tmp_path / "z.db"))):
        err = cli_fails(capsys, demo_db, 1, *args, role="operator")
        assert "role_forbidden" in err, args
