"""Integrity proofs: fingerprints, tables and clean/failing verdicts."""

from seasonline import integrity_proofs
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import reconcile_demo, refused


def test_proof_all_checks_clean_on_demo(repo: Repository, demo: dict) -> None:
    proof = integrity_proofs.check_proof(repo)
    assert proof["clean"] is True and proof["check_count"] == 20
    assert proof["violations"] == 0 and proof["failing"] == []
    for row in proof["checks"]:
        assert len(row["sql_sha256"]) == 64 and row["tables"]


def test_proof_one_check_names_tables(repo: Repository, demo: dict) -> None:
    proof = integrity_proofs.check_proof(repo, check="fixture-self-play")
    assert proof["check_count"] == 1
    assert proof["checks"][0]["tables"] == ["fixtures"]
    with refused("integrity_check_unknown", InputError):
        integrity_proofs.check_proof(repo, check="no-such-check")


def test_proof_failing_check_is_named(repo: Repository, setup: dict,
                                      fixture: dict) -> None:
    repo.store.execute(
        "UPDATE fixtures SET away_team_id = home_team_id WHERE id = ?",
        (int(fixture["id"]),))
    proof = integrity_proofs.check_proof(repo, check="fixture-self-play")
    assert proof["clean"] is False and proof["violations"] == 1
    assert proof["failing"] == ["fixture-self-play"]


def test_repair_proof_clean_after_repair(repo: Repository, demo: dict) -> None:
    reconcile_demo(repo)
    proof = integrity_proofs.repair_proof(repo)
    assert proof["clean"] is True and proof["drift_rows"] == 0
    assert proof["writes"] == [] and proof["unreconciled"]


def test_repair_proof_groups_drift_without_writing(repo: Repository,
                                                   demo: dict) -> None:
    reconcile_demo(repo)
    repo.store.execute("UPDATE teams SET points = points + 7 WHERE id = 1")
    repo.store.execute(
        "UPDATE invoices SET balance_cents = balance_cents + 5 WHERE id = 1")
    proof = integrity_proofs.repair_proof(repo)
    assert proof["clean"] is False and proof["drift_rows"] >= 2
    team_write = next(write for write in proof["writes"]
                      if write["entity"] == "team")
    points = next(field for field in team_write["fields"]
                  if field["field"] == "points")
    assert points["delta"] == -7
    assert repo.get("team", 1)["points"] == points["stored"]  # unwritten
