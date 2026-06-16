
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    decide_transfer,
    league_setup,
    make_suspension,
    offer_waitlist,
    refused,
    request_transfer,
    respond_waitlist,
    send_communication,
)


def _communication(repo: Repository, **payload: object) -> dict:
    communication_base: dict = {"audience": "all-teams", "subject": "Season start",
                  "body": "Fixtures are published."}
    communication_base.update(payload)
    return repo.create("communication", communication_base, actor=ACTOR, at=AT, status="draft")


def test_send_communication_counts_recipients(repo: Repository) -> None:
    league_setup(repo, ("Alpha", "Beta", "Gamma"))
    test_comm = _communication(repo)
    test_sent = send_communication(repo, test_comm)
    assert test_sent["status"] == "sent"
    assert test_sent["recipients"] == 3
    assert test_sent["sent_on"] == "2026-08-25"
    with refused("communication_not_sendable"):
        send_communication(repo, test_comm, "2026-08-26")


def test_send_to_empty_audience_refused(repo: Repository) -> None:
    league_setup(repo)
    test_comm = _communication(repo, audience="officials")
    with refused("audience_empty"):
        send_communication(repo, test_comm)


def test_transfer_moves_registration_atomically(repo: Repository, setup: dict,
        alpha: dict, beta: dict, player: dict, alpha_registration: dict) -> None:
    test_original = alpha_registration
    transfer = request_transfer(repo, player, beta, fee_cents=25000)
    assert transfer["from_team_id"] == alpha["id"]
    with refused("transfer_open"):
        request_transfer(repo, player, beta, requested_on="2026-09-16")
    test_outcome = decide_transfer(repo, transfer, approve=True, effective_on="2026-09-20",)
    assert test_outcome["transfer"]["status"] == "completed"
    test_new_registration = test_outcome["registration"]
    assert test_new_registration["team_id"] == beta["id"]
    assert test_new_registration["status"] == "pending"
    assert repo.get("registration", int(test_original["id"]))["status"] == "transferred"


def test_transfer_rejected_keeps_registration(repo: Repository, setup: dict,
        alpha: dict, beta: dict, player: dict, alpha_registration: dict) -> None:
    test_original = alpha_registration
    transfer = request_transfer(repo, player, beta)
    outcome = decide_transfer(repo, transfer, approve=False, reason="registration window closed",)
    assert outcome["transfer"]["status"] == "rejected"
    assert outcome["registration"] is None
    assert repo.get("registration", int(test_original["id"]))["status"] == "approved"


def _waitlist(repo: Repository, setup: dict, name: str = "Newtown") -> dict:
    return repo.create("waitlist-entry", {
        "division_id": setup["division"]["id"], "team_name": name,
        "contact_name": "Pat Organiser", "contact_email": "pat@example.org",
        "joined_on": "2026-08-01",}, actor=ACTOR, at=AT, status="waiting")


def test_waitlist_offer_accept_creates_forming_team(repo: Repository, setup: dict) -> None:
    accepted_entry = _waitlist(repo, setup)
    offered = offer_waitlist(repo, accepted_entry, "2026-08-10", offer_days=7, division_capacity=4,
    )
    assert offered["status"] == "offered"
    assert offered["offer_expires_on"] == "2026-08-17"
    test_outcome = respond_waitlist(repo, accepted_entry, accept=True, on="2026-08-15")
    assert test_outcome["entry"]["status"] == "accepted"
    assert test_outcome["team"]["name"] == "Newtown"
    assert test_outcome["team"]["status"] == "forming"


def test_waitlist_offer_expiry_is_recorded(repo: Repository, setup: dict) -> None:
    test_expiring_entry = _waitlist(repo, setup)
    offer_waitlist(repo, test_expiring_entry, "2026-08-10", offer_days=7,
    )
    with refused("offer_expired"):
        respond_waitlist(repo, test_expiring_entry, accept=True, on="2026-08-20")
    assert repo.get("waitlist-entry", int(test_expiring_entry["id"]))["status"] == "expired"


def test_waitlist_division_full_refused(repo: Repository) -> None:
    test_setup = league_setup(repo)  # two active teams
    test_refused_entry = _waitlist(repo, test_setup)
    with refused("division_full"):
        offer_waitlist(repo, test_refused_entry, "2026-08-10", division_capacity=2)


def test_communication_trail_drift_and_actors(repo: Repository, db_path, capsys) -> None:
    from tests.factories import cli_json

    league_setup(repo, ("Alpha", "Beta"))
    test_comm = _communication(repo)
    send_communication(repo, test_comm)
    league_setup(repo, ("Gamma",))
    test_trail = cli_json(capsys, str(db_path), "communication", "trail",
                     "--communication-id", str(test_comm["id"]), "--as-of", "2026-09-01")
    assert test_trail["status"] == "sent"
    assert test_trail["stored_recipients"] == 2
    assert test_trail["live_recipients"] == 3
    assert test_trail["recipient_drift"] == 1
    assert test_trail["blockers"] == ["recipient_drift"]
    assert test_trail["actors"] == [ACTOR]
    assert [test_entry["action"] for test_entry in test_trail["entries"]]


def test_communication_trail_overdue_scheduled(repo: Repository) -> None:
    from seasonline.communications_trail import communication_trail

    league_setup(repo)
    test_comm = _communication(repo, scheduled_on="2026-08-20")
    repo.domain_transition("communication", int(test_comm["id"]), "scheduled", ACTOR, AT)
    test_trail = communication_trail(repo, int(test_comm["id"]), as_of="2026-08-21")
    assert test_trail["overdue"] is True
    assert test_trail["blockers"] == ["scheduled_overdue"]
    test_on_time = communication_trail(repo, int(test_comm["id"]), as_of="2026-08-20")
    assert test_on_time["overdue"] is False
    assert test_on_time["ok"] is True


def test_transfer_refuses_suspended_player(
        repo: Repository, setup: dict, alpha: dict, beta: dict,
        player: dict, alpha_registration: dict) -> None:
    make_suspension(repo, player, starts_on="2026-09-20")
    transfer = request_transfer(repo, player, beta)
    with refused("transfer_ineligible"):
        decide_transfer(repo, transfer, approve=True, effective_on="2026-09-25")
    assert repo.get("registration", int(alpha_registration["id"]))["status"] == "approved"


def test_transfer_decide_enforces_window_and_clearance(
        repo: Repository, setup: dict, alpha: dict, beta: dict,
        player: dict, alpha_registration: dict) -> None:
    late = request_transfer(repo, player, beta, requested_on="2026-10-01")
    with refused("transfer_ineligible"):
        decide_transfer(repo, late, approve=True, effective_on="2026-10-05")
    assert repo.get("registration", int(alpha_registration["id"]))["status"] == "approved"


def test_transfer_effective_before_request_refused(
        repo: Repository, setup: dict, alpha: dict, beta: dict,
        player: dict, alpha_registration: dict) -> None:
    transfer = request_transfer(repo, player, beta, requested_on="2026-09-15")
    with refused("transfer_effective_before_request"):
        decide_transfer(repo, transfer, approve=True, effective_on="2026-09-10")


def test_transfer_without_clearance_refused(
        repo: Repository, setup: dict, alpha: dict, beta: dict,
        player: dict, alpha_registration: dict) -> None:
    transfer = request_transfer(repo, player, beta, requested_on="2026-09-15")
    with refused("transfer_ineligible"):
        decide_transfer(repo, transfer, approve=True, effective_on="2026-09-20",
                        clearance_certificate=False)
    outcome = decide_transfer(repo, transfer, approve=True,
                              effective_on="2026-09-20",
                              clearance_certificate=True)
    assert outcome["transfer"]["status"] == "completed"
