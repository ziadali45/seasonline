"""Factory wrappers: shared actor/clock and row-id spelling, exact."""

from tests.factories import (
    ACTOR,
    AT,
    add_invoice_line,
    cancel_fixture,
    confirm_booking,
    create_invoice,
    dismiss_case,
    issue_invoice,
    lock_sheet,
    make_case,
    make_player,
    postpone_fixture,
    record_clearance,
    record_result,
    register_for,
    request_booking,
    submit_sheet,
    void_invoice,
)


def _audit_actors(repo) -> set[str]:
    return {str(row["actor"]) for row in repo.store.query(
        "SELECT DISTINCT actor FROM audit_log")}


def test_row_wrappers_audit_the_shared_actor(repo, setup, fixture) -> None:
    postponed = postpone_fixture(repo, fixture, "waterlogged pitch")  # row wrapper
    assert (postponed["status"], postponed["id"]) == ("postponed", fixture["id"])
    assert postponed["postponed_reason"] == "waterlogged pitch"
    assert _audit_actors(repo) == {ACTOR}
    rows = repo.store.query("SELECT DISTINCT at FROM audit_log")
    assert {str(row["at"]) for row in rows} == {AT}


def test_cancel_wrapper_names_row_and_reason(repo, setup, fixture) -> None:
    cancelled = cancel_fixture(repo, fixture, "venue closed")
    assert (cancelled["status"], cancelled["postponed_reason"]) == ("cancelled", None)
    assert int(cancelled["id"]) == int(fixture["id"])


def test_invoice_wrappers_round_trip_money(repo, setup) -> None:
    invoice = create_invoice(repo, setup, description="Factory probe",
                             team_id=int(setup["teams"][0]["id"]))  # Alpha
    line = add_invoice_line(repo, invoice, description="Season fee",
                            quantity=2, unit_cents=150_00)
    assert line["amount_cents"] == 300_00
    issued = issue_invoice(repo, invoice, as_of="2026-08-02")
    assert issued["status"] == "issued"
    assert issued["total_cents"] == 300_00
    assert issued["balance_cents"] == 300_00
    voided = void_invoice(repo, issued, "raised in error")
    assert (voided["status"], voided["balance_cents"]) == ("void", 300_00)


def test_booking_wrappers_confirm_the_request(repo, setup) -> None:
    booking = request_booking(repo, setup)
    assert (booking["status"], booking["pitch"]) == ("requested", 1)
    assert booking["booked_on"] == "2026-09-06"
    confirmed = confirm_booking(repo, booking)  # row wrapper
    assert (confirmed["status"], confirmed["purpose"]) == ("confirmed", "training")
    assert int(confirmed["id"]) == int(booking["id"])


def test_sheet_wrappers_submit_then_lock(repo, setup, fixture, alpha) -> None:
    players = [make_player(repo, f"Sheet Player {index}")
               for index in range(2)]
    for player in players:
        register_for(repo, player, alpha)  # approved for Alpha
        record_clearance(repo, player)
    sheet = submit_sheet(repo, fixture, alpha, players)
    assert (sheet["status"], sheet["formation"]) == ("submitted", None)
    assert sheet["starters"] == ",".join(
        str(int(player["id"])) for player in players)
    locked = lock_sheet(repo, sheet)
    assert locked["status"] == "locked"


def test_case_wrapper_dismisses_with_reason(repo, setup, alpha) -> None:
    player = make_player(repo, "Case Player")
    case = make_case(repo, player, alpha)
    dismissed = dismiss_case(repo, case, "no case to answer")
    assert (dismissed["status"], dismissed["offence"]) == ("dismissed", "dissent")


def test_result_wrapper_records_exact_score(repo, setup, fixture) -> None:
    result = record_result(repo, fixture, 3, 1)  # Alpha wins 3-1
    assert result["home_score"] == 3
    assert result["away_score"] == 1
    stored = repo.get("fixture", int(fixture["id"]))
    assert stored["status"] == "played"
    assert stored["home_score"] == 3
    assert stored["away_score"] == 1
