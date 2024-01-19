"""Guarded report handlers: verdict refusal spelled from the report."""

from pathlib import Path

import pytest

from seasonline import portability
from seasonline.cli_handlers import HANDLERS
from seasonline.cli_registry import ADMIN_VERBS
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from seasonline.store import Store
from tests.factories import ACTOR, AT, refused


def _call(repo: Repository, key: str, **args: object) -> object:
    return HANDLERS[key](repo, dict(args), ACTOR, AT)


def test_path_verbs_share_one_required_path_flag() -> None:
    path_leaves = {"export", "import", "backup", "restore", "bundle validate",
                   "bundle plan", "bundle manifest", "bundle dry-run",
                   "backup-verify", "backup-restore-proof"}
    declared = {verb.name: verb for verb in ADMIN_VERBS}
    assert path_leaves <= set(declared)
    for leaf in sorted(path_leaves):
        flags = [(arg.name, arg.kind, arg.required)
                 for arg in declared[leaf].args]
        assert flags == [("path", "text", True)], leaf
    assert declared["restore"].role == "admin"
    assert declared["export"].role == "supervisor"
    assert declared["backup-verify"].handler == "backup_verify"


def test_bundle_manifest_and_plan_handlers_read_exported_file(
        repo: Repository, demo: dict, tmp_path: Path) -> None:
    bundle_path = tmp_path / "guarded-bundle.json"
    exported = _call(repo, "export", path=str(bundle_path))
    assert isinstance(exported, dict) and exported["rows"] > 40
    manifest = _call(repo, "bundle_manifest", path=str(bundle_path))
    assert isinstance(manifest, dict)
    assert manifest["entities"]["team"]["rows"] == 4
    plan = _call(repo, "bundle_plan", path=str(bundle_path))
    assert isinstance(plan, dict) and plan["ok"] is True
    compared = _call(repo, "bundle_compare", left=str(bundle_path),
                     right=str(bundle_path))
    assert isinstance(compared, dict) and compared["identical"] is True


def test_bundle_validate_refuses_tampered_rows_with_problem_codes(
        repo: Repository, demo: dict, tmp_path: Path) -> None:
    bundle_path = tmp_path / "tampered-bundle.json"
    _call(repo, "export", path=str(bundle_path))
    bundle = portability.read_bundle(bundle_path)
    bundle["tables"]["team"][0]["division_id"] = 987654
    portability.write_bundle_data(bundle, bundle_path)
    with refused("bundle_invalid", RefusalError, "problem(s)"):
        _call(repo, "bundle_validate", path=str(bundle_path))


def test_backup_verify_handler_refuses_tampered_chain(
        repo: Repository, store: Store, demo: dict,
        tmp_path: Path) -> None:
    backup_path = tmp_path / "guarded-backup.db"
    portability.backup_database(store, backup_path)
    clean = _call(repo, "backup_verify", path=str(backup_path))
    assert isinstance(clean, dict) and clean["ok"] is True
    with Store.open(backup_path) as tamper:
        tamper.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 2")
    with refused("backup_invalid", RefusalError, "audit_chain"):
        _call(repo, "backup_verify", path=str(backup_path))
    with refused("backup_invalid", RefusalError, "restore would be unsafe"):
        _call(repo, "backup_restore_proof", path=str(backup_path))


def test_audit_segment_and_integrity_proof_handlers_pass_clean(
        repo: Repository, demo: dict) -> None:
    segment = _call(repo, "audit_segment", from_id=1, to_id=3)
    assert isinstance(segment, dict) and segment["ok"] is True
    assert segment["rows"] == 3 and segment["missing_ids"] == []
    proof = _call(repo, "integrity_proof", check=None)
    assert isinstance(proof, dict) and proof["clean"] is True
    assert proof["violations"] == 0


@pytest.mark.parametrize(("key", "args", "code"), [
    ("audit_segment", {"from_id": 9001, "to_id": 9003},
     "audit_segment_broken"),
])
def test_guarded_handlers_refuse_negative_verdicts(
        repo: Repository, demo: dict, key: str, args: dict,
        code: str) -> None:
    with refused(code, RefusalError):
        _call(repo, key, **args)
    with refused("integrity_check_unknown", InputError, "no-such-check-zz"):
        _call(repo, "integrity_proof", check="no-such-check-zz")
