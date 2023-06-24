import pytest

from seasonline import domain_compliance
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, make_player, register_approved


def _document(repo: Repository, title: str, expires_on: str | None,
              status: str = "valid") -> dict:
    return repo.create("document", {
        "owner_type": "league", "owner_id": 1, "title": title,
        "document_type": "insurance", "issued_on": "2026-01-01",
        "expires_on": expires_on,
    }, actor=ACTOR, at=AT, status=status)


def test_document_status_derivation() -> None:
    status = domain_compliance.document_status_on
    assert status(None, as_of="2026-09-01") == "valid"
    assert status("2027-06-01", as_of="2026-09-01") == "valid"
    assert status("2026-09-30", as_of="2026-09-01") == "expiring"
    assert status("2026-09-01", as_of="2026-09-01") == "expiring"
    assert status("2026-08-31", as_of="2026-09-01") == "expired"
    assert status("2026-10-15", as_of="2026-09-01", warn_days=60) == "expiring"


def test_refresh_documents_sweep(repo: Repository) -> None:
    soon = _document(repo, "Insurance", "2026-09-20")
    gone = _document(repo, "Licence", "2026-08-01")
    fine = _document(repo, "Constitution", "2028-01-01")
    old = _document(repo, "Old insurance", "2025-01-01", status="superseded")
    counts = domain_compliance.refresh_documents(
        repo, as_of="2026-09-01", actor=ACTOR, at=AT
    )
    assert counts == {"expiring": 1, "expired": 1, "valid": 0, "unchanged": 1}
    assert repo.get("document", int(soon["id"]))["status"] == "expiring"
    assert repo.get("document", int(gone["id"]))["status"] == "expired"
    assert repo.get("document", int(fine["id"]))["status"] == "valid"
    assert repo.get("document", int(old["id"]))["status"] == "superseded"
    again = domain_compliance.refresh_documents(
        repo, as_of="2026-09-01", actor=ACTOR, at=AT
    )
    assert again["unchanged"] == 3


def test_clearance_supersedes_and_covers(
    repo: Repository, setup: dict
) -> None:
    player = make_player(repo, "Alex Star")
    first = domain_compliance.record_clearance(
        repo, player_id=int(player["id"]), cleared_on="2026-08-01",
        expires_on="2027-08-01", actor=ACTOR, at=AT, provider="Clinic",
    )
    assert domain_compliance.clearance_on(
        repo, int(player["id"]), on="2026-09-05"
    )["id"] == first["id"]
    second = domain_compliance.record_clearance(
        repo, player_id=int(player["id"]), cleared_on="2026-11-01",
        expires_on="2027-11-01", actor=ACTOR, at=AT,
        clearance_type="return-to-play",
    )
    assert repo.get(
        "medical-clearance", int(first["id"])
    )["status"] == "expired"
    assert domain_compliance.clearance_on(
        repo, int(player["id"]), on="2026-11-02"
    )["id"] == second["id"]
    assert domain_compliance.clearance_on(
        repo, int(player["id"]), on="2026-07-01"
    ) is None


def test_clearance_input_refusals(repo: Repository) -> None:
    player = make_player(repo, "Alex Star")
    with pytest.raises(InputError) as caught:
        domain_compliance.record_clearance(
            repo, player_id=int(player["id"]), cleared_on="2026-08-01",
            expires_on="2026-08-01", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "clearance_window"
    with pytest.raises(InputError) as caught:
        domain_compliance.record_clearance(
            repo, player_id=int(player["id"]), cleared_on="2026-08-01",
            expires_on="2027-08-01", actor=ACTOR, at=AT,
            clearance_type="restricted",
        )
    assert caught.value.code == "clearance_restrictions"


def test_players_without_clearance(repo: Repository, setup: dict) -> None:
    alpha = setup["teams"][0]
    covered = make_player(repo, "Covered Player")
    uncovered = make_player(repo, "Uncovered Player")
    register_approved(repo, int(covered["id"]), int(alpha["id"]))
    register_approved(repo, int(uncovered["id"]), int(alpha["id"]))
    domain_compliance.record_clearance(
        repo, player_id=int(covered["id"]), cleared_on="2026-08-01",
        expires_on="2027-08-01", actor=ACTOR, at=AT,
    )
    rows = domain_compliance.players_without_clearance(
        repo, season_id=int(setup["season"]["id"]), as_of="2026-09-05"
    )
    assert [row["full_name"] for row in rows] == ["Uncovered Player"]
    assert rows[0]["team"] == "Alpha"


def test_revoke_clearance(repo: Repository) -> None:
    player = make_player(repo, "Alex Star")
    clearance = domain_compliance.record_clearance(
        repo, player_id=int(player["id"]), cleared_on="2026-08-01",
        expires_on="2027-08-01", actor=ACTOR, at=AT,
    )
    revoked = domain_compliance.revoke_clearance(
        repo, int(clearance["id"]), actor=ACTOR, at=AT,
        reason="provider withdrew clearance",
    )
    assert revoked["status"] == "revoked"
    with pytest.raises(RefusalError):
        domain_compliance.revoke_clearance(
            repo, int(clearance["id"]), actor=ACTOR, at=AT, reason="again"
        )
