"""Rebooking cascade: displaced league fixtures find clean dates."""

from datetime import date, timedelta

from seasonline.cup_planning import CupFixtureSlot
from seasonline.cup_rebooking import LeagueFixture, rebooking_plan
from seasonline.errors import InputError
from tests.factories import assert_refusals

SAT = date(2026, 9, 5)


def _slot(team: int, competition: str, offset: int) -> CupFixtureSlot:
    return CupFixtureSlot(team, competition, SAT + timedelta(days=offset))


def test_displaced_fixture_rebooks_after_buffer() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT)]
    slots = [_slot(10, "league", 0), _slot(20, "league", 0),
             _slot(10, "cup", 2)]
    lines = rebooking_plan(fixtures, slots, min_gap_days=3)
    assert lines[0].rebook_status == "rebooked"
    # Cup on +2 blocks candidates within 3 days: earliest clean is +6.
    assert lines[0].rebook_proposed_on == SAT + timedelta(days=6)
    assert lines[0].rebook_delay_days == 6
    assert lines[0].rebook_cup_on == SAT + timedelta(days=2)


def test_stands_and_no_slot() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT),
                LeagueFixture(2, 30, 40, SAT)]
    slots = [_slot(10, "league", 0), _slot(30, "cup", 0),
             *[_slot(30, "league", offset) for offset in range(0, 30, 2)]]
    lines = rebooking_plan(fixtures, slots, min_gap_days=3,
                           horizon_days=14)
    by_id = {line.rebook_fixture_id: line for line in lines}
    assert by_id[1].rebook_status == "stands"
    assert by_id[1].rebook_proposed_on is None
    assert by_id[2].rebook_status == "no_slot"
    assert by_id[2].rebook_delay_days == 0


def test_cascade_reservations_do_not_collide() -> None:
    fixtures = [LeagueFixture(1, 10, 20, SAT),
                LeagueFixture(2, 10, 30, SAT + timedelta(days=1))]
    slots = [_slot(10, "cup", 0)]
    lines = rebooking_plan(fixtures, slots, min_gap_days=2)
    proposed = [line.rebook_proposed_on for line in lines]
    assert proposed[0] == SAT + timedelta(days=3)
    # Second fixture cannot land within 2 days of the reservation.
    assert proposed[1] == SAT + timedelta(days=6)


def test_rebooking_refusals() -> None:
    fixture = LeagueFixture(1, 10, 20, SAT)
    cases = (
        ("rebook_fixtures_empty", lambda: rebooking_plan([], [])),
        ("rebook_fixture_self",
         lambda: rebooking_plan([LeagueFixture(1, 10, 10, SAT)], [])),
        ("rebook_fixture_duplicate",
         lambda: rebooking_plan([fixture, fixture], [])),
        ("rebook_gap", lambda: rebooking_plan([fixture], [],
                                              min_gap_days=15)),
        ("rebook_horizon", lambda: rebooking_plan([fixture], [],
                                                  horizon_days=0)),
    )
    assert_refusals(cases, InputError)
