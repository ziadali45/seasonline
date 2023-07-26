"""Exact-value tests for fixture candidates, rest, venues, postponements."""

from datetime import date

import pytest

from seasonline.errors import InputError
from seasonline.scheduling_plan import (
    FixtureCandidate,
    SlotCandidate,
    rank_postponement_slots,
    rest_day_violations,
    venue_double_bookings,
)

DISTANCES = {(10, 20): 50, (10, 30): 80, (20, 30): 30}
HOMES = {1: 10, 2: 20, 3: 30, 4: 40}


def fx(fid, home, away, *, venue=10, pitch=1, day=1, kickoff=900, duration=120, rnd=0):
    return FixtureCandidate(fid, home, away, venue, pitch, date(2026, 3, day),
                            kickoff, duration, rnd)


def _rank(slots, **overrides):
    options = {"min_rest_days": 0, **overrides}
    return rank_postponement_slots(fx(9, 1, 2), [], slots, **options)


def test_candidate_end_and_teams() -> None:
    candidate = fx(7, 3, 4, kickoff=1020, duration=105, rnd=2)
    assert (candidate.end_minutes, candidate.team_ids, candidate.round_no) == (1125, (3, 4), 2)


def test_rest_violation_exact_shortfall() -> None:
    fixtures = [fx(1, 1, 2, day=1), fx(2, 1, 3, day=3), fx(3, 1, 4, day=7)]
    found = rest_day_violations(fixtures, 2)
    assert [(v.team_id, v.first_fixture_id, v.second_fixture_id) for v in found] == [(1, 1, 2)]
    assert (found[0].clear_days, found[0].required_days, found[0].shortfall_days) == (1, 2, 1)


@pytest.mark.parametrize(("second_day", "clear", "shortfall"), [
    (1, -1, 3), (2, 0, 2), (3, 1, 1),])
def test_rest_same_and_adjacent_days(second_day, clear, shortfall) -> None:
    pair = [fx(1, 1, 2, day=1), fx(2, 3, 1, day=second_day, kickoff=1200)]
    violation = rest_day_violations(pair, 2)[0]
    assert (violation.clear_days, violation.shortfall_days) == (clear, shortfall)


def test_rest_boundary_and_ordering() -> None:
    # Monday to Thursday clears Tuesday/Wednesday: exactly a two-day rule.
    assert rest_day_violations([fx(1, 1, 2, day=2), fx(2, 1, 3, day=5)], 2) == ()
    crowded = [fx(1, 1, 2, day=1), fx(2, 1, 3, day=2), fx(3, 4, 5, day=1),
               fx(4, 4, 6, day=1, kickoff=1200)]
    ordered = rest_day_violations(crowded, 1)
    assert [(v.team_id, v.shortfall_days) for v in ordered] == [(4, 2), (1, 1)]


def test_venue_double_booking_overlap_minutes() -> None:
    fixtures = [fx(1, 1, 2, kickoff=900), fx(2, 3, 4, kickoff=960),
                fx(3, 5, 6, pitch=2, kickoff=960), fx(4, 7, 8, kickoff=1080),
                fx(5, 9, 10, venue=None, kickoff=930)]
    clashes = venue_double_bookings(fixtures)
    assert [(c.venue_id, c.pitch, c.first_fixture_id, c.second_fixture_id,
             c.overlap_minutes) for c in clashes] == [(10, 1, 1, 2, 60)]


def test_venue_clash_contained_and_other_day() -> None:
    fixtures = [fx(1, 1, 2, kickoff=900, duration=180), fx(2, 3, 4, kickoff=960, duration=30),
                fx(3, 5, 6, day=2, kickoff=960)]
    assert [c.overlap_minutes for c in venue_double_bookings(fixtures)] == [30]


def _postponement_calendar():
    return [fx(1, 1, 3, venue=10, day=1), fx(2, 2, 4, venue=20, day=2),
            fx(5, 3, 4, venue=10, day=5)]


def test_postponement_ranking_scores_and_reasons() -> None:
    postponed = fx(9, 1, 2, venue=10, day=1)
    slots = [SlotCandidate(date(2026, 3, 3), 900, 10, 1),
             SlotCandidate(date(2026, 3, 4), 900, 10, 1),
             SlotCandidate(date(2026, 3, 5), 900, 10, 1),
             SlotCandidate(date(2026, 3, 6), 900, 30, 1)]
    ranked = rank_postponement_slots(postponed, _postponement_calendar(), slots,
                                     min_rest_days=1, home_venues=HOMES,
                                     distances=DISTANCES)
    assert [a.slot.day.day for a in ranked] == [4, 6, 3, 5]
    assert [(a.feasible, a.score, a.rest_margin_days, a.travel_km) for a in ranked] == [
        (True, 80, 0, 100), (True, 64, 2, 220), (False, 76, -1, 100),
        (False, 84, 1, 100)]
    assert ranked[2].reasons == ("rest_shortfall:2:1",)
    assert ranked[3].reasons == ("venue_booked:5",)
    assert ranked[0].reasons == ranked[1].reasons == ()


def test_postponement_team_busy_and_free_calendar() -> None:
    postponed = fx(11, 1, 2, venue=10, day=2)
    busy = rank_postponement_slots(
        postponed, [fx(1, 3, 1, venue=20, day=4, kickoff=600)],
        [SlotCandidate(date(2026, 3, 4), 900, 10, 1)], min_rest_days=0)
    assert busy[0].reasons == ("team_busy:1:1",)
    free = rank_postponement_slots(postponed, [],
                                   [SlotCandidate(date(2026, 3, 4), 900, 10, 1)],
                                   min_rest_days=2)
    assert (free[0].feasible, free[0].score, free[0].rest_margin_days,
            free[0].travel_km) == (True, 140, None, 0)


def test_postponement_unknown_distance_blocks_slot() -> None:
    postponed = fx(9, 1, 4, venue=10, day=1)
    ranked = rank_postponement_slots(
        postponed, [], [SlotCandidate(date(2026, 3, 4), 900, 30, 1)],
        min_rest_days=0, home_venues=HOMES, distances=DISTANCES)
    assert ranked[0].feasible is False
    assert ranked[0].reasons == ("distance_unknown:4:30",)
    assert ranked[0].travel_km == 160


def test_postponement_tie_breaks_by_kickoff_then_venue() -> None:
    postponed = fx(12, 1, 2, venue=10, day=3)
    slots = [SlotCandidate(date(2026, 3, 9), 1200, 10, 1),
             SlotCandidate(date(2026, 3, 9), 900, 20, 1),
             SlotCandidate(date(2026, 3, 9), 900, 10, 2)]
    ranked = rank_postponement_slots(postponed, [], slots, min_rest_days=0)
    assert [(a.slot.kickoff_minutes, a.slot.venue_id, a.slot.pitch)
            for a in ranked] == [(900, 10, 2), (900, 20, 1), (1200, 10, 1)]


@pytest.mark.parametrize(("call", "code"), [
    (lambda: fx(1, 2, 2), "plan_self_fixture"),
    (lambda: fx(1, 1, 2, kickoff=1440), "plan_kickoff_range"),
    (lambda: fx(1, 1, 2, kickoff=-1), "plan_kickoff_range"),
    (lambda: fx(1, 1, 2, duration=0), "plan_duration"),
    (lambda: fx(1, 1, 2, kickoff=1400, duration=41), "plan_duration"),
    (lambda: fx(1, 1, 2, pitch=0), "plan_pitch"),
    (lambda: fx(1, 1, 2, rnd=-1), "plan_round_no"),
    (lambda: rest_day_violations([], -1), "plan_rest_days"),
    (lambda: rest_day_violations([fx(1, 1, 2), fx(1, 3, 4)], 0), "plan_duplicate_fixture"),
    (lambda: venue_double_bookings([fx(2, 1, 2), fx(2, 3, 4)]), "plan_duplicate_fixture"),
    (lambda: _rank([]), "plan_no_slots"),
    (lambda: _rank([SlotCandidate(date(2026, 3, 4), 900, 10, 1)] * 2),
     "plan_duplicate_slot"),
    (lambda: _rank([SlotCandidate(date(2026, 3, 4), 900, 10, 1)], home_venues=HOMES),
     "plan_travel_model"),
    (lambda: _rank([SlotCandidate(date(2026, 3, 4), 900, 10, 0)]), "plan_slot_shape"),
    (lambda: _rank([SlotCandidate(date(2026, 3, 4), 1400, 10, 1)]), "plan_slot_shape"),
    (lambda: _rank([SlotCandidate(date(2026, 3, 4), 900, 10, 1)], min_rest_days=-2),
     "plan_rest_days"),])
def test_planning_refusal_codes(call, code) -> None:
    with pytest.raises(InputError) as caught:
        call()
    assert caught.value.code == code