"""Exact tests for multi-competition congestion, rest and displacement."""

from datetime import date as CupDay

from seasonline.cup_planning import CupFixtureSlot, congestion_profile
from tests.factories import assert_refusals


def _slot(team: int, competition: str, day: int) -> CupFixtureSlot:
    return CupFixtureSlot(team, competition, CupDay(2026, 9, day))


def test_congestion_counts_cup_and_league_in_one_window():
    slots = [_slot(1, "league", 5), _slot(1, "cup", 8), _slot(1, "league", 12),
             _slot(1, "cup", 15), _slot(1, "league", 19), _slot(2, "league", 5),
             _slot(2, "league", 19)]
    lines = congestion_profile(slots, window_days=14, max_fixtures=4)
    assert [line.congested_team_id for line in lines] == [1, 2]
    alpha, beta = lines
    assert (alpha.congested_total, alpha.congested_cup_total) == (5, 2)
    assert (alpha.busiest_window_start, alpha.busiest_window_count) == (CupDay(2026, 9, 5), 4)
    assert alpha.busiest_window_competitions == ("cup", "league")
    assert (alpha.windows_over_limit, alpha.congestion_basis_points) == (0, 10000)
    assert alpha.congestion_verdict == "at_limit"
    assert (beta.busiest_window_count, beta.congestion_verdict) == (1, "clear")
    assert beta.congestion_basis_points == 2500


def test_congestion_overload_and_window_edges_are_inclusive():
    slots = [_slot(7, "league", 1), _slot(7, "cup", 3), _slot(7, "league", 5),
             _slot(7, "cup", 7), _slot(7, "league", 8), _slot(7, "league", 22)]
    line = congestion_profile(slots, window_days=8, max_fixtures=4)[0]
    assert (line.busiest_window_start, line.busiest_window_count) == (CupDay(2026, 9, 1), 5)
    assert line.windows_over_limit == 1
    assert (line.congestion_basis_points, line.congestion_verdict) == (12500, "overloaded")
    narrower = congestion_profile(slots, window_days=7, max_fixtures=4)[0]
    assert narrower.busiest_window_count == 4


def test_congestion_same_day_two_competitions_is_legal_and_counted():
    line = congestion_profile([_slot(3, "league", 10), _slot(3, "cup", 10)],
                              window_days=1, max_fixtures=1)[0]
    assert (line.busiest_window_count, line.congestion_verdict) == (2, "overloaded")
    assert line.congested_cup_total == 1


def test_congestion_refusals_are_typed():
    good = [_slot(1, "league", 5)]
    assert_refusals([("cup_slots_empty", lambda: congestion_profile([])),
        ("cup_window_days", lambda: congestion_profile(good, window_days=0)),
        ("cup_window_days", lambda: congestion_profile(good, window_days=63)),
        ("cup_window_limit", lambda: congestion_profile(good, max_fixtures=0)),
        ("cup_competition_blank", lambda: congestion_profile(good, cup_competition=" ")),
        ("cup_slot_team", lambda: congestion_profile([_slot(0, "league", 5)])),
        ("cup_slot_competition", lambda: congestion_profile([_slot(1, " ", 5)])),
        ("cup_slot_duplicate", lambda: congestion_profile(good + good)),
    ])
