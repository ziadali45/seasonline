
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    decide_transfer,
    league_setup,
    offer_waitlist,
    refused,
    request_transfer,
    respond_waitlist,
    send_communication,
)


def _communication(repo: Repository, **payload: object) -> dict:
    base: dict = {"audience": "all-teams", "subject": "Season start",
                  "body": "Fixtures are published."}
    base.update(payload)
    return repo.create("communication", base, actor=ACTOR, at=AT, status="draft")


def test_send_communication_counts_recipients(repo: Repository) -> None:
    league_setup(repo, ("Alpha", "Beta", "Gamma"))
    comm = _communication(repo)
    sent = send_communication(repo, comm)
    assert sent["status"] == "sent"
    assert sent["recipients"] == 3
    assert sent["sent_on"] == "2026-08-25"
    with refused("communication_not_sendable"):
        send_communication(repo, comm, "2026-08-26")


def test_send_to_empty_audience_refused(repo: Repository) -> None:
    league_setup(repo)
    comm = _communication(repo, audience="officials")
    with refused("audience_empty"):
        send_communication(repo, comm)


def test_transfer_moves_registration_atomically(repo: Repository, setup: dict,
        alpha: dict, beta: dict, player: dict,
        alpha_registration: dict) -> None:
    original = alpha_registration
    transfer = request_transfer(repo, player, beta, fee_cents=25000)
    assert transfer["from_team_id"] == alpha["id"]
    with refused("transfer_open"):
        request_transfer(repo, player, beta, requested_on="2026-10-02")
    outcome = decide_transfer(repo, transfer, approve=True, effective_on="2026-10-05",
    )
    assert outcome["transfer"]["status"] == "completed"
    new_registration = outcome["registration"]
    assert new_registration["team_id"] == beta["id"]
    assert new_registration["status"] == "pending"
    assert repo.get("registration", int(original["id"]))["status"] == "transferred"


def test_transfer_rejected_keeps_registration(repo: Repository, setup: dict,
        alpha: dict, beta: dict, player: dict,
        alpha_registration: dict) -> None:
    original = alpha_registration
    transfer = request_transfer(repo, player, beta)
    outcome = decide_transfer(repo, transfer, approve=False, reason="registration window closed",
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


def test_waitlist_offer_accept_creates_forming_team(repo: Repository, setup: dict) -> None:
    accepted_entry = _waitlist(repo, setup)
    offered = offer_waitlist(repo, accepted_entry, "2026-08-10",
        offer_days=7, division_capacity=4,
    )
    assert offered["status"] == "offered"
    assert offered["offer_expires_on"] == "2026-08-17"
    outcome = respond_waitlist(repo, accepted_entry, accept=True, on="2026-08-15")
    assert outcome["entry"]["status"] == "accepted"
    assert outcome["team"]["name"] == "Newtown"
    assert outcome["team"]["status"] == "forming"


def test_waitlist_offer_expiry_is_recorded(repo: Repository, setup: dict) -> None:
    expiring_entry = _waitlist(repo, setup)
    offer_waitlist(repo, expiring_entry, "2026-08-10",
        offer_days=7,
    )
    with refused("offer_expired"):
        respond_waitlist(repo, expiring_entry, accept=True, on="2026-08-20")
    assert repo.get("waitlist-entry", int(expiring_entry["id"]))["status"] == "expired"


def test_waitlist_division_full_refused(repo: Repository) -> None:
    setup = league_setup(repo)  # two active teams
    refused_entry = _waitlist(repo, setup)
    with refused("division_full"):
        offer_waitlist(repo, refused_entry, "2026-08-10", division_capacity=2)


def test_communication_trail_drift_and_actors(repo: Repository, db_path,
                                              capsys) -> None:
    from tests.factories import cli_json

    league_setup(repo, ("Alpha", "Beta"))
    comm = _communication(repo)
    send_communication(repo, comm)
    league_setup(repo, ("Gamma",))
    trail = cli_json(capsys, str(db_path), "communication", "trail",
                     "--communication-id", str(comm["id"]),
                     "--as-of", "2026-09-01")
    assert trail["status"] == "sent"
    assert trail["stored_recipients"] == 2
    assert trail["live_recipients"] == 3
    assert trail["recipient_drift"] == 1
    assert trail["blockers"] == ["recipient_drift"]
    assert trail["actors"] == [ACTOR]
    assert [entry["action"] for entry in trail["entries"]]


def test_communication_trail_overdue_scheduled(repo: Repository) -> None:
    from seasonline.communications_trail import communication_trail

    league_setup(repo)
    comm = _communication(repo, scheduled_on="2026-08-20")
    repo.domain_transition("communication", int(comm["id"]), "scheduled",
                           ACTOR, AT)
    trail = communication_trail(repo, int(comm["id"]), as_of="2026-08-21")
    assert trail["overdue"] is True
    assert trail["blockers"] == ["scheduled_overdue"]
    on_time = communication_trail(repo, int(comm["id"]), as_of="2026-08-20")
    assert on_time["overdue"] is False
    assert on_time["ok"] is True
