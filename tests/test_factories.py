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


def test_defaults_wrappers_apply_setup_defaults(repo, setup, fixture) -> None:
    from tests.factories import assign_official, fixture_conflicts, make_official

    assert fixture["scheduled_on"] == "2026-09-05"
    assert fixture["kickoff_at"] == "15:00"
    assert (fixture["pitch"], fixture["round_number"]) == (1, 1)
    conflicts = fixture_conflicts(repo, setup, setup["teams"][0],
                                  setup["teams"][1],
                                  scheduled_on="2026-09-12")
    assert conflicts == []
    official = make_official(repo, "Defaults Ref")
    assignment = assign_official(repo, fixture, official)
    assert (assignment["assignment_role"], assignment["status"]) == (
        "referee", "offered")


def test_defaults_wrappers_honour_overrides(repo, setup) -> None:
    from tests.factories import make_fixture, request_booking

    moved = make_fixture(repo, setup, scheduled_on="2026-09-19",
                         kickoff_at="18:30", pitch=2, round_number=7)
    assert (moved["scheduled_on"], moved["kickoff_at"]) == (
        "2026-09-19", "18:30")
    assert (moved["pitch"], moved["round_number"]) == (2, 7)
    booking = request_booking(repo, setup, purpose="cup final",
                              booked_on="2026-09-20")
    assert (booking["purpose"], booking["booked_on"]) == (
        "cup final", "2026-09-20")
    assert (booking["starts_at"], booking["ends_at"]) == ("10:00", "12:00")


def test_defaults_payment_wrapper_allocates(repo, setup) -> None:
    from tests.factories import issued_invoice, team_payment

    invoice = issued_invoice(repo, setup, 80_00, "2026-08-31")
    outcome = team_payment(repo, setup, 80_00)
    wrapper_payment = outcome["payment"]
    assert wrapper_payment["received_on"] == "2026-08-10"
    assert (wrapper_payment["status"], wrapper_payment["amount_cents"]) == ("allocated", 80_00)
    assert [row["amount_cents"] for row in outcome["allocations"]] == [80_00]
    settled = repo.get("invoice", int(invoice["id"]))
    assert (settled["status"], settled["balance_cents"]) == ("paid", 0)


def test_defaults_clearance_wrapper_dates(repo, setup, alpha) -> None:
    from tests.factories import clearance_on, make_player, record_clearance

    player = make_player(repo, "Clearance Probe")
    clearance = record_clearance(repo, player)  # one-year default
    assert (clearance["cleared_on"], clearance["expires_on"]) == (
        "2026-08-01", "2027-08-01")
    assert clearance_on(repo, player, "2026-09-05")["id"] == clearance["id"]
    assert clearance_on(repo, player, "2027-08-02") is None


def test_refusal_batch_runs_cases_and_labels_failures() -> None:
    import pytest

    from seasonline.errors import InputError
    from tests.factories import refusal_batch

    def refuse(code: str) -> None:
        raise InputError(code, "declared refusal")

    with refusal_batch("probe_batch") as batch:
        batch.case("probe_one", lambda: refuse("probe_one"))
        batch.case("probe_two", lambda: refuse("probe_two"))
    with (pytest.raises(AssertionError, match="refusal batch probe_wrong"),
          refusal_batch("probe_wrong") as batch):
        batch.case("probe_one", lambda: refuse("probe_other"))
    with (pytest.raises(AssertionError,
                        match="refusal batch probe_empty is empty"),
          refusal_batch("probe_empty")):
        pass
