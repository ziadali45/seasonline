"""Result confirmation windows: confirm, dispute and correct deadlines."""

from datetime import date

import pytest

from seasonline import matchday_changes
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import record_result, refused, result_confirmation

RECORDED = date(2026, 9, 5)


@pytest.mark.parametrize(
    ("status", "as_of", "state", "allowed"), [
        ("recorded", date(2026, 9, 5), "awaiting_confirmation", (True, True, True)),
        ("recorded", date(2026, 9, 12), "awaiting_confirmation", (True, True, True)),
        ("recorded", date(2026, 9, 13), "confirmation_overdue", (True, True, True)),
        ("recorded", date(2026, 9, 19), "confirmation_overdue", (True, True, True)),
        ("recorded", date(2026, 9, 20), "closed", (False, False, False)),
        ("verified", date(2026, 9, 19), "confirmed", (False, True, True)),
        ("verified", date(2026, 9, 20), "locked", (False, False, False)),
        ("disputed", date(2026, 9, 19), "disputed", (True, False, True)),
        ("disputed", date(2026, 9, 20), "disputed_closed",
         (True, False, False)),
        ("void", date(2026, 9, 6), "void", (False, False, False))])
def test_confirmation_windows_are_inclusive(
        status: str, as_of: date, state: str,
        allowed: tuple[bool, bool, bool]) -> None:
    view = matchday_changes.confirmation_state(status, RECORDED, as_of)
    assert view.state == state
    assert (view.can_confirm, view.can_dispute, view.can_correct) == allowed
    assert view.confirm_by == date(2026, 9, 12)
    assert view.dispute_by == date(2026, 9, 19)
    assert view.days_since_recorded == (as_of - RECORDED).days

    with refused("unknown_result_status", InputError):
        matchday_changes.confirmation_state("pending", RECORDED, RECORDED)
    with refused("confirmation_before_recorded", InputError):
        matchday_changes.confirmation_state(
            "recorded", RECORDED, date(2026, 9, 4))


def test_result_confirmation_view_over_stored_result(
        repo: Repository, setup: dict, fixture: dict) -> None:
    result = record_result(repo, fixture, 2, 1, notes="delegate sheet")
    view = result_confirmation(repo, result, "2026-09-13")
    assert view["state"] == "confirmation_overdue"
    assert view["confirm_by"] == "2026-09-12"
    assert view["dispute_by"] == "2026-09-19"
    assert view["days_since_recorded"] == 8
    assert view["fixture_id"] == fixture["id"]

    from tests.factories import correct_result
    corrected = correct_result(repo, result, 2, 2)
    assert corrected["status"] == "recorded"
    assert (corrected["home_score"], corrected["away_score"]) == (2, 2)
    assert corrected["notes"] == (
        "delegate sheet; corrected 2026-09-10: referee report amended")
    stored_fixture = repo.get("fixture", int(fixture["id"]))
    assert (stored_fixture["home_score"],
            stored_fixture["away_score"]) == (2, 2)

    from tests.factories import make_fixture, verify_result

    return_fixture = make_fixture(repo, setup, round_number=2,
                                  scheduled_on="2026-09-12",
                                  home_team_id=int(setup["teams"][1]["id"]),
                                  away_team_id=int(setup["teams"][0]["id"]))
    result = record_result(repo, return_fixture, 1, 0,
                           recorded_on="2026-09-12", home_half_score=1)
    verify_result(repo, result)
    with refused("half_score_exceeds_corrected"):
        correct_result(repo, result, 0, 0, corrected_on="2026-09-15")
    corrected = correct_result(repo, result, 1, 1,
                               corrected_on="2026-09-26")
    assert corrected["status"] == "disputed"
    with refused("result_correction_unchanged"):
        correct_result(repo, corrected, 1, 1, corrected_on="2026-09-26")
    with refused("result_correction_closed"):
        correct_result(repo, corrected, 2, 1, corrected_on="2026-09-27")
    with refused("reason_required", InputError):
        correct_result(repo, corrected, 2, 1, reason="  ")
