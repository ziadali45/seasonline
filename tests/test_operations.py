import pytest

from seasonline import domain_operations
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR, AT, league_setup, make_player, register_approved,
)


def _communication(repo: Repository, **payload: object) -> dict:
    base: dict = {"audience": "all-teams", "subject": "Season start",
                  "body": "Fixtures are published."}
    base.update(payload)
    return repo.create("communication", base, actor=ACTOR, at=AT, status="draft")


def test_send_communication_counts_recipients(repo: Repository) -> None:
    league_setup(repo, ("Alpha", "Beta", "Gamma"))
    comm = _communication(repo)
    sent = domain_operations.send_communication(
        repo, int(comm["id"]), sent_on="2026-08-25", actor=ACTOR, at=AT
    )
    assert sent["status"] == "sent"
    assert sent["recipients"] == 3
    assert sent["sent_on"] == "2026-08-25"
    with pytest.raises(RefusalError) as caught:
        domain_operations.send_communication(
            repo, int(comm["id"]), sent_on="2026-08-26", actor=ACTOR, at=AT
        )
    assert caught.value.code == "communication_not_sendable"


def test_send_to_empty_audience_refused(repo: Repository) -> None:
    league_setup(repo)
    comm = _communication(repo, audience="officials")
    with pytest.raises(RefusalError) as caught:
        domain_operations.send_communication(
            repo, int(comm["id"]), sent_on="2026-08-25", actor=ACTOR, at=AT
        )
    assert caught.value.code == "audience_empty"


def test_transfer_moves_registration_atomically(repo: Repository) -> None:
    setup = league_setup(repo)
    alpha, beta = setup["teams"]
    player = make_player(repo, "Alex Star")
    original = register_approved(repo, int(player["id"]), int(alpha["id"]))
    transfer = domain_operations.request_transfer(
        repo, player_id=int(player["id"]), to_team_id=int(beta["id"]),
        requested_on="2026-10-01", actor=ACTOR, at=AT, fee_cents=25000,
    )
    assert transfer["from_team_id"] == alpha["id"]
    with pytest.raises(RefusalError) as caught:
        domain_operations.request_transfer(
            repo, player_id=int(player["id"]), to_team_id=int(beta["id"]),
            requested_on="2026-10-02", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "transfer_open"
    outcome = domain_operations.decide_transfer(
        repo, int(transfer["id"]), approve=True, actor=ACTOR, at=AT,
        effective_on="2026-10-05",
    )
    assert outcome["transfer"]["status"] == "completed"
    new_registration = outcome["registration"]
    assert new_registration["team_id"] == beta["id"]
    assert new_registration["status"] == "pending"
    assert repo.get("registration", int(original["id"]))["status"] == "transferred"


def test_transfer_rejected_keeps_registration(repo: Repository) -> None:
    setup = league_setup(repo)
    alpha, beta = setup["teams"]
    player = make_player(repo, "Alex Star")
    original = register_approved(repo, int(player["id"]), int(alpha["id"]))
    transfer = domain_operations.request_transfer(
        repo, player_id=int(player["id"]), to_team_id=int(beta["id"]),
        requested_on="2026-10-01", actor=ACTOR, at=AT,
    )
    outcome = domain_operations.decide_transfer(
        repo, int(transfer["id"]), approve=False, actor=ACTOR, at=AT,
        reason="registration window closed",
    )
    assert outcome["transfer"]["status"] == "rejected"
    assert outcome["registration"] is None
    assert repo.get("registration", int(original["id"]))["status"] == "approved"


def _waitlist(repo: Repository, setup: dict, name: str = "Newtown") -> dict:
    return repo.create("waitlist-entry", {
        "division_id": setup["division"]["id"], "team_name": name,
        "contact_name": "Pat Organiser", "contact_email": "pat@example.org",
        "joined_on": "2026-08-01",
    }, actor=ACTOR, at=AT, status="waiting")


def test_waitlist_offer_accept_creates_forming_team(repo: Repository) -> None:
    setup = league_setup(repo)
    entry = _waitlist(repo, setup)
    offered = domain_operations.offer_waitlist_place(
        repo, int(entry["id"]), offered_on="2026-08-10", actor=ACTOR, at=AT,
        offer_days=7, division_capacity=4,
    )
    assert offered["status"] == "offered"
    assert offered["offer_expires_on"] == "2026-08-17"
    outcome = domain_operations.respond_waitlist_offer(
        repo, int(entry["id"]), accept=True, on="2026-08-15",
        actor=ACTOR, at=AT,
    )
    assert outcome["entry"]["status"] == "accepted"
    assert outcome["team"]["name"] == "Newtown"
    assert outcome["team"]["status"] == "forming"


def test_waitlist_offer_expiry_is_recorded(repo: Repository) -> None:
    setup = league_setup(repo)
    entry = _waitlist(repo, setup)
    domain_operations.offer_waitlist_place(
        repo, int(entry["id"]), offered_on="2026-08-10", actor=ACTOR, at=AT,
        offer_days=7,
    )
    with pytest.raises(RefusalError) as caught:
        domain_operations.respond_waitlist_offer(
            repo, int(entry["id"]), accept=True, on="2026-08-20",
            actor=ACTOR, at=AT,
        )
    assert caught.value.code == "offer_expired"
    assert repo.get("waitlist-entry", int(entry["id"]))["status"] == "expired"


def test_waitlist_division_full_refused(repo: Repository) -> None:
    setup = league_setup(repo)  # two active teams
    entry = _waitlist(repo, setup)
    with pytest.raises(RefusalError) as caught:
        domain_operations.offer_waitlist_place(
            repo, int(entry["id"]), offered_on="2026-08-10", actor=ACTOR,
            at=AT, division_capacity=2,
        )
    assert caught.value.code == "division_full"
