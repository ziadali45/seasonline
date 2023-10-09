"""Mirrored calendar planning: exact pairings, venues, pitches, refusals."""

from datetime import date

import pytest

from seasonline import fixture_planning as plan
from seasonline.errors import InputError
from tests.factories import assert_refusals

TEAMS = (11, 22, 33, 44)
VENUES = {11: 101, 22: 102, 33: 101, 44: None}


def _calendar() -> tuple[plan.PlannedFixture, ...]:
    return plan.mirrored_calendar(TEAMS, VENUES, first_round_on=date(2026, 9, 5),
                                  kickoff_minutes=900)


def test_mirrored_calendar_shape_and_dates() -> None:
    rows = _calendar()
    assert len(rows) == 12
    assert [row.round_number for row in rows] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]
    assert [row.leg for row in rows] == [1] * 6 + [2] * 6
    assert rows[0].scheduled_on == date(2026, 9, 5)
    assert rows[-1].scheduled_on == date(2026, 10, 10)
    assert {row.kickoff_minutes for row in rows} == {900}


def test_every_pairing_meets_twice_home_and_away() -> None:
    rows = _calendar()
    assert set(plan.pairing_counts(rows).values()) == {2}
    assert len(plan.pairing_counts(rows)) == 6
    assert plan.home_counts(rows) == {11: 3, 22: 3, 33: 3, 44: 3}
    assert plan.mirror_errors(rows) == ()


def test_venue_swap_and_pitch_numbering() -> None:
    rows = _calendar()
    for original, mirror in zip(rows[:6], rows[6:], strict=True):
        assert mirror.venue_id == VENUES[mirror.home_team_id]
        assert (mirror.home_team_id, mirror.away_team_id) == (
            original.away_team_id, original.home_team_id)
    shared = [row for row in rows if row.venue_id == 101]
    assert shared and max(row.pitch for row in shared) == 2
    assert all(row.pitch == 1 for row in rows if row.venue_id is None)


def test_odd_team_count_mirrors_with_byes() -> None:
    rows = plan.mirrored_calendar((1, 2, 3, 4, 5), {}, first_round_on=date(2027, 1, 2),
                                  kickoff_minutes=600, round_gap_days=14)
    assert len(rows) == 20
    assert set(plan.pairing_counts(rows).values()) == {2}
    assert rows[-1].scheduled_on == date(2027, 5, 8)


def test_calendar_input_refusals() -> None:
    assert_refusals([
        ("calendar_gap", lambda: plan.mirrored_calendar(
            TEAMS, VENUES, first_round_on=date(2026, 9, 5), kickoff_minutes=900,
            round_gap_days=0)),
        ("calendar_kickoff", lambda: plan.mirrored_calendar(
            TEAMS, VENUES, first_round_on=date(2026, 9, 5), kickoff_minutes=1440)),
        ("calendar_venue_team", lambda: plan.mirrored_calendar(
            TEAMS, {99: 101}, first_round_on=date(2026, 9, 5), kickoff_minutes=900)),
        ("round_robin_teams", lambda: plan.mirrored_calendar(
            (11,), {}, first_round_on=date(2026, 9, 5), kickoff_minutes=900)),
    ], InputError)


@pytest.mark.parametrize("broken", ["leg", "swap", "date"])
def test_mirror_errors_name_the_defect(broken: str) -> None:
    rows = list(_calendar())
    if broken == "leg":
        rows = rows[:-1]
    elif broken == "swap":
        rows[6] = plan.PlannedFixture(4, 2, rows[6].away_team_id,
                                      rows[6].home_team_id, None, 1,
                                      rows[6].scheduled_on, 900)
    else:
        rows[6] = plan.PlannedFixture(4, 2, rows[6].home_team_id,
                                      rows[6].away_team_id, rows[6].venue_id, 1,
                                      rows[0].scheduled_on, 900)
    assert plan.mirror_errors(rows)
