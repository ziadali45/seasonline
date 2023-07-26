"""Exact-value tests for fairness, travel and kickoff-spacing audits."""

from datetime import date

import pytest

from seasonline.errors import InputError
from seasonline.scheduling_audit import (
    fairness_audit,
    kickoff_spacing_violations,
    travel_burden,
)
from seasonline.scheduling_plan import FixtureCandidate

DISTANCES = {(20, 30): 30, (10, 30): 80, (10, 20): 50}
HOMES = {4: 40, 3: 30, 2: 20, 1: 10}


def fx(fid, home, away, *, venue=10, pitch=1, day=1, kickoff=900, duration=120):
    return FixtureCandidate(fixture_id=fid, home_team_id=home, away_team_id=away,
                            venue_id=venue, pitch=pitch, day=date(2026, 3, day),
                            kickoff_minutes=kickoff, duration_minutes=duration)


def test_kickoff_spacing_gap_and_boundary() -> None:
    tight = [fx(1, 1, 2, kickoff=900), fx(2, 3, 4, kickoff=1030),
             fx(3, 5, 6, kickoff=1180)]
    found = kickoff_spacing_violations(tight, 30)
    assert [(v.first_fixture_id, v.second_fixture_id, v.gap_minutes,
             v.required_minutes) for v in found] == [(1, 2, 10, 30)]
    assert kickoff_spacing_violations(tight, 10) == ()


def test_kickoff_spacing_overlap_is_negative_gap() -> None:
    pair = [fx(1, 1, 2, kickoff=900), fx(2, 3, 4, kickoff=990)]
    breach = kickoff_spacing_violations(pair, 0)[0]
    assert (breach.day, breach.gap_minutes) == (date(2026, 3, 1), -30)


def test_fairness_breaks_streaks_and_venue_clashes() -> None:
    rounds = [[(1, 2), (3, 4)], [(1, 3), (4, 2)], [(2, 1), (3, 4)]]
    audit = fairness_audit(rounds, {1: 10, 2: 20, 3: 10, 4: 30})
    by_team = {team.team_id: team for team in audit.teams}
    assert (by_team[1].home_count, by_team[1].away_count, by_team[1].breaks) == (2, 1, 1)
    assert (by_team[2].longest_away_streak, by_team[2].longest_home_streak) == (2, 1)
    assert (by_team[3].breaks, by_team[4].breaks) == (0, 0)
    assert [team.team_id for team in audit.teams] == [1, 2, 3, 4]
    assert [(r.round_no, r.fixture_count, r.venue_clashes, r.home_team_ids)
            for r in audit.rounds] == [(1, 2, 1, (1, 3)), (2, 2, 0, (1, 4)),
                                       (3, 2, 0, (2, 3))]
    assert (audit.total_breaks, audit.max_streak) == (2, 2)


def test_fairness_bye_breaks_streak_without_a_break() -> None:
    audit = fairness_audit([[(1, 2)], [(3, 1)], [(1, 2)]])
    patterns = {team.team_id: team for team in audit.teams}
    assert (patterns[2].away_count, patterns[2].longest_away_streak,
            patterns[2].breaks) == (2, 1, 0)
    assert (patterns[3].home_count, patterns[3].away_count) == (1, 0)
    assert [r.venue_clashes for r in audit.rounds] == [0, 0, 0]


def test_fairness_all_home_run() -> None:
    audit = fairness_audit([[(1, 2)], [(1, 3)], [(1, 4)], [(1, 5)]])
    leader = audit.teams[0]
    assert (leader.team_id, leader.longest_home_streak, leader.breaks) == (1, 4, 3)
    assert audit.max_streak == 4


def test_travel_burden_round_trips_ranked() -> None:
    fixtures = [fx(1, 1, 2, venue=10), fx(2, 2, 3, venue=20, day=8),
                fx(3, 3, 1, venue=30, day=15)]
    burdens = travel_burden(fixtures, HOMES, DISTANCES)
    assert [(b.team_id, b.total_km, b.longest_leg_km, b.travelled_legs, b.away_trips)
            for b in burdens] == [(1, 160, 160, 1, 1), (2, 100, 100, 1, 1),
                                  (3, 60, 60, 1, 1)]


def test_travel_neutral_venue_charges_host_too() -> None:
    burdens = travel_burden([fx(1, 1, 2, venue=30)], HOMES, DISTANCES)
    assert [(b.team_id, b.total_km, b.away_trips) for b in burdens] == [(1, 160, 0),
                                                                        (2, 60, 1)]


def test_travel_symmetric_distance_lookup() -> None:
    burdens = travel_burden([fx(1, 2, 1, venue=20)], HOMES, {(20, 10): 50})
    assert {b.team_id: b.total_km for b in burdens} == {1: 100, 2: 0}


@pytest.mark.parametrize(("attempt", "expected_code"), [
    (lambda: kickoff_spacing_violations([], -5), "plan_spacing_gap"),
    (lambda: fairness_audit([]), "plan_no_rounds"),
    (lambda: fairness_audit([[(1, 1)]]), "plan_self_fixture"),
    (lambda: fairness_audit([[(1, 2), (3, 1)]]), "plan_round_duplicate"),
    (lambda: travel_burden([fx(1, 1, 2, venue=None)], HOMES, DISTANCES),
     "plan_venue_missing"),
    (lambda: travel_burden([fx(1, 1, 9)], HOMES, DISTANCES), "plan_home_venue_missing"),
    (lambda: travel_burden([fx(1, 1, 4, venue=30)], HOMES, DISTANCES),
     "plan_distance_missing"),
    (lambda: travel_burden([fx(1, 1, 2)], HOMES, {(10, 20): -3}),
     "plan_distance_negative"),])
def test_audit_refusal_codes(attempt, expected_code) -> None:
    with pytest.raises(InputError) as refusal:
        attempt()
    assert refusal.value.code == expected_code