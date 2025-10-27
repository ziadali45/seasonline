"""Property tests: invariants over exhaustive small domains and seeded
random cases.  No hypothesis dependency -- the domains that matter here
(cents, small leagues, bracket sizes) are enumerable or seedable, and a
fixed seed keeps failures reproducible in CI.
"""

from __future__ import annotations

import itertools
import random
from collections import Counter

import pytest

from seasonline.domain_playoffs import seed_order
from seasonline.domain_standings import Scoring, compute_table
from seasonline.errors import InputError
from seasonline.fixture_planning import (
    home_counts,
    mirror_errors,
    mirrored_calendar,
    pairing_counts,
    round_robin_rounds,
)
from seasonline.money import allocate_cents, format_cents, parse_cents, percent_cents, split_cents
from tests.factories import refusal_batch, refused


@pytest.mark.parametrize("total", [-10001, -999, -1, 0, 1, 7, 100, 9999, 123456])
@pytest.mark.parametrize("parts", [1, 2, 3, 4, 5, 7, 12, 24])
def test_split_cents_always_sums_exactly(total: int, parts: int) -> None:
    shares = split_cents(total, parts)
    assert sum(shares) == total and len(shares) == parts
    assert max(shares) - min(shares) <= 1, (total, parts, shares)


@pytest.mark.parametrize("weights", [[1], [1, 1], [2, 3, 5], [0, 4, 0, 6],
                                     [10, 1, 1, 1], [7, 7, 7, 7, 7]])
@pytest.mark.parametrize("total", [-5000, -3, 0, 3, 10000, 99991])
def test_allocate_cents_exact_and_weight_fair(weights: list[int], total: int) -> None:
    shares = allocate_cents(total, weights)
    assert sum(shares) == total, (weights, total, shares)
    for weight, share in zip(weights, shares, strict=True):
        exact_floor = abs(total) * weight // sum(weights)
        assert exact_floor <= abs(share) <= exact_floor + 1, (weight, share)
        assert weight != 0 or share == 0, (weights, shares)


def test_allocate_cents_refuses_degenerate_weights() -> None:
    with refusal_batch("allocate_cents_refuses_degenerate_weights") as case:
        case('allocate_weights', lambda: allocate_cents(100, []))
        case("allocate_weights", lambda: allocate_cents(100, [0, 0, 0]))
        case("allocate_weights", lambda: allocate_cents(100, [3, -1, 2]))
        case('split_parts', lambda: split_cents(100, 0))


@pytest.mark.parametrize("cents", [-123456, -100, -99, -1, 0, 1, 5, 50, 99, 100,
                                   101, 123456789])
def test_money_format_parse_round_trip(cents: int) -> None:
    assert parse_cents(format_cents(cents)) == cents


@pytest.mark.parametrize(("amount", "basis_points"), [(10000, 250), (999, 333),
                                                      (-999, 333), (1, 9999),
                                                      (123456, 1), (500, 10000)])
def test_percent_cents_floors_toward_zero(amount: int, basis_points: int) -> None:
    result = percent_cents(amount, basis_points)
    assert abs(result) * 10000 <= abs(amount * basis_points)
    assert (abs(result) + 1) * 10000 > abs(amount * basis_points)
    assert result == 0 or (result < 0) == (amount < 0)


def _seeded_results(team_count: int, seed: int) -> list[tuple[int, int, int, int]]:
    rng = random.Random(seed)
    fixtures = [(home, away) for home, away in
                itertools.permutations(range(1, team_count + 1), 2)]
    return [(home, away, rng.randrange(5), rng.randrange(5))
            for home, away in fixtures]


@pytest.mark.parametrize(("team_count", "seed"), [(4, 11), (5, 22), (6, 33), (8, 44)])
def test_table_invariants_over_seeded_seasons(team_count: int, seed: int) -> None:
    teams = [(index, f"Team {index}") for index in range(1, team_count + 1)]
    results = _seeded_results(team_count, seed)
    table = compute_table(teams, results)
    assert sum(line.played for line in table) == 2 * len(results)
    assert sum(line.won for line in table) == sum(line.lost for line in table)
    assert sum(line.drawn for line in table) % 2 == 0
    assert sum(line.score_for for line in table) == sum(
        line.score_against for line in table)
    assert sum(line.difference for line in table) == 0
    decisive = sum(1 for _, _, home, away in results if home != away)
    drawn = len(results) - decisive
    assert sum(line.points for line in table) == 3 * decisive + 2 * drawn
    points_order = [line.points for line in table]
    assert points_order == sorted(points_order, reverse=True)
    for line in table:
        assert line.played == line.won + line.drawn + line.lost, line
        assert line.points == 3 * line.won + line.drawn, line
        assert len(line.form) == line.played, line


@pytest.mark.parametrize("scoring", [Scoring(3, 1, 0), Scoring(2, 1, 0),
                                     Scoring(5, 2, 1), Scoring(4, 0, 0)])
def test_table_points_follow_scoring_rules(scoring: Scoring) -> None:
    teams = [(1, "Alpha"), (2, "Beta"), (3, "Gamma")]
    results = [(1, 2, 2, 0), (2, 3, 1, 1), (3, 1, 0, 3), (1, 3, 1, 1)]
    table = compute_table(teams, results, scoring=scoring)
    by_id = {line.team_id: line for line in table}
    assert by_id[1].points == 2 * scoring.win + scoring.draw
    assert by_id[2].points == scoring.loss + scoring.draw
    assert by_id[3].points == 2 * scoring.draw + scoring.loss
    assert table[0].team_id == 1


def test_table_deductions_and_disciplinary_apply() -> None:
    teams = [(1, "Alpha"), (2, "Beta")]
    table = compute_table(teams, [(1, 2, 1, 0)], deductions={1: 4},
                          disciplinary={2: 7})
    by_id = {line.team_id: line for line in table}
    assert (by_id[1].points, by_id[1].deducted) == (-1, 4)
    assert by_id[2].disciplinary == 7 and table[0].team_id == 2


@pytest.mark.parametrize("team_count", [2, 3, 4, 5, 6, 7, 8, 9, 10, 12])
def test_round_robin_pairs_everyone_once(team_count: int) -> None:
    rounds = round_robin_rounds(list(range(1, team_count + 1)))
    pairings = Counter(frozenset(pair) for pairs in rounds for pair in pairs)
    expected = {frozenset(pair) for pair in
                itertools.combinations(range(1, team_count + 1), 2)}
    assert set(pairings) == expected and set(pairings.values()) == {1}
    for pairs in rounds:
        playing = [team for pair in pairs for team in pair]
        assert len(playing) == len(set(playing)), pairs


@pytest.mark.parametrize("team_count", [4, 5, 6, 8])
def test_double_round_robin_mirrors_venues(team_count: int) -> None:
    rounds = round_robin_rounds(list(range(1, team_count + 1)), double=True)
    homes = Counter(home for pairs in rounds for home, _ in pairs)
    aways = Counter(away for pairs in rounds for _, away in pairs)
    assert homes == aways, (homes, aways)
    ordered = Counter(pair for pairs in rounds for pair in pairs)
    assert set(ordered.values()) == {1} and len(ordered) == team_count * (team_count - 1)


@pytest.mark.parametrize("size", [2, 4, 8, 16, 32, 64])
def test_seed_order_is_fair_permutation(size: int) -> None:
    order = seed_order(size)
    assert sorted(order) == list(range(1, size + 1))
    first_round_pairs = [(order[index], order[index + 1])
                         for index in range(0, size, 2)]
    assert {sum(pair) for pair in first_round_pairs} == {size + 1}
    assert order[0] == 1 and order[1] == size


@pytest.mark.parametrize("size", [0, 1, 3, 5, 6, 7, 12, -8])
def test_seed_order_refuses_non_powers_of_two(size: int) -> None:
    with refused("bracket_size", InputError):
        seed_order(size)


@pytest.mark.parametrize("team_count", [2, 3, 4, 5, 6, 7, 8])
def test_mirrored_calendar_invariants(team_count: int) -> None:
    from datetime import date

    team_ids = list(range(1, team_count + 1))
    venues = {team: 100 + team for team in team_ids}
    rows = mirrored_calendar(team_ids, venues, first_round_on=date(2026, 9, 5),
                             kickoff_minutes=900, round_gap_days=7)
    assert mirror_errors(rows) == ()
    assert set(pairing_counts(rows).values()) == {2}
    expected_home = team_count - 1
    assert set(home_counts(rows).values()) == {expected_home}
    for calendar_row in rows:
        assert calendar_row.venue_id == venues[calendar_row.home_team_id]
        assert calendar_row.home_team_id != calendar_row.away_team_id
    rounds = sorted({row.round_number for row in rows})
    assert rounds == list(range(1, len(rounds) + 1))
    by_round: dict[int, list[int]] = {}
    for round_row in rows:
        by_round.setdefault(round_row.round_number, []).extend(
            [round_row.home_team_id, round_row.away_team_id])
    for playing in by_round.values():
        assert len(playing) == len(set(playing))
