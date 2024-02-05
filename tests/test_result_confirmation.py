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
    result = record_result(repo, fixture, 2, 1)
    view = result_confirmation(repo, result, "2026-09-13")
    assert view["state"] == "confirmation_overdue"
    assert view["confirm_by"] == "2026-09-12"
    assert view["dispute_by"] == "2026-09-19"
    assert view["days_since_recorded"] == 8
    assert view["fixture_id"] == fixture["id"]
