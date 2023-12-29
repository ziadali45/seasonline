"""Integrity proofs: fingerprints, tables and clean/failing verdicts."""

from seasonline import integrity_proofs
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import refused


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
