"""Exact-value tests for zones, magic numbers, form and schedule outlooks."""

from fractions import Fraction

import pytest

from seasonline.errors import InputError
from seasonline.standings_outlook import (
    form_window_points,
    head_to_head_order,
    magic_number,
    remaining_counts,
    strength_of_schedule,
    zone_certainty,
)
from seasonline.standings_projection import ProjectionRow, ProjectionScoring, top_n_status

ROWS = [ProjectionRow(1, "Alpha", 30, played=18, difference=15, scored=38),
        ProjectionRow(2, "Beta", 27, played=17, difference=9, scored=31),
        ProjectionRow(3, "Gamma", 24, played=17, difference=2, scored=25),
        ProjectionRow(4, "Delta", 10, played=18, difference=-19, scored=11)]
REMAINING = {4: 2, 3: 3, 2: 3, 1: 2}


def test_zone_certainty_for_leader_and_tail() -> None:
    leader = zone_certainty(ROWS, REMAINING, 1, promotion_places=2, relegation_places=1)
    assert (leader.champion_clinched, leader.promotion_clinched,
            leader.promotion_eliminated) == (False, False, False)
    assert (leader.relegation_certain, leader.relegation_avoided) == (False, True)
    tail = zone_certainty(ROWS, REMAINING, 4, promotion_places=2, relegation_places=1)
    assert (tail.promotion_eliminated, tail.relegation_certain,
            tail.relegation_avoided) == (True, True, False)


def test_zone_certainty_sealed_promotion() -> None:
    rows = [ProjectionRow(1, "Up", 44), ProjectionRow(2, "Nearly", 40),
            ProjectionRow(3, "Mid", 20), ProjectionRow(4, "Down", 8)]
    verdict = zone_certainty(rows, {1: 1, 2: 1, 3: 2, 4: 1}, 1,
                             promotion_places=2, relegation_places=1)
    assert (verdict.champion_clinched, verdict.promotion_clinched) == (True, True)
    assert verdict.relegation_avoided is True


@pytest.mark.parametrize(("team", "top_n", "needed", "possible", "gain"), [
    (1, 1, 7, False, 6), (1, 2, 4, True, 6), (2, 1, 10, False, 9),
    (4, 4, 0, True, 6), (3, 3, 0, True, 9), (4, 3, 24, False, 6),])
def test_magic_numbers(team, top_n, needed, possible, gain) -> None:
    verdict = magic_number(ROWS, REMAINING, team, top_n)
    assert (verdict.points, verdict.achievable, verdict.max_gain) == (
        needed, possible, gain)


def test_magic_number_zero_when_already_sealed() -> None:
    rows = [ProjectionRow(1, "Sealed", 40), ProjectionRow(2, "Far", 20)]
    verdict = magic_number(rows, {1: 2, 2: 2}, 1)
    assert (verdict.points, verdict.achievable) == (0, True)
    assert top_n_status(rows, {1: 2, 2: 2}, 1, 1).clinched is True


@pytest.mark.parametrize(("results", "window", "played", "points", "average"), [
    (["W", "D", "L", "W", "W"], 3, 3, 6, Fraction(2)),
    (["W", "D", "L", "W", "W"], 4, 4, 7, Fraction(7, 4)),
    (["W", "D"], 5, 2, 4, Fraction(2)),
    ([], 3, 0, 0, Fraction(0)),
    (["L", "L", "D"], 2, 2, 1, Fraction(1, 2)),])
def test_form_window_points_exact(results, window, played, points, average) -> None:
    form = form_window_points(results, window)
    assert (form.played, form.points, form.points_per_match) == (played, points, average)


def test_form_window_counts_and_custom_scoring() -> None:
    form = form_window_points("WDLDW", 5, ProjectionScoring(win=2, draw=1, loss=0))
    assert (form.wins, form.draws, form.losses, form.points) == (2, 2, 1, 6)


def test_head_to_head_mini_table_ordering() -> None:
    tied = [ProjectionRow(1, "One", 20, difference=30, scored=50),
            ProjectionRow(2, "Two", 20, difference=-5, scored=10),
            ProjectionRow(3, "Three", 20, difference=9, scored=44)]
    results = [(1, 2, 2, 0), (2, 3, 3, 0), (3, 1, 1, 0), (1, 9, 8, 0)]
    ordered = head_to_head_order(tied, results)
    assert [line.team_id for line in ordered] == [2, 1, 3]
    assert [(line.played, line.won, line.lost, line.scored, line.conceded,
             line.points, line.difference) for line in ordered] == [
        (2, 1, 1, 3, 2, 3, 1), (2, 1, 1, 2, 1, 3, 1), (2, 1, 1, 1, 3, 3, -2)]


def test_head_to_head_draws_then_overall_difference() -> None:
    tied = [ProjectionRow(1, "One", 9, difference=2, scored=9),
            ProjectionRow(2, "Two", 9, difference=7, scored=8),
            ProjectionRow(3, "Three", 9, difference=7, scored=11)]
    results = [(1, 2, 1, 1), (2, 3, 1, 1), (3, 1, 1, 1)]
    lines = head_to_head_order(tied, results)
    # Identical mini lines: overall difference, then overall scored decides.
    assert [line.team_id for line in lines] == [3, 2, 1]
    assert [line.points for line in lines] == [2, 2, 2]
    assert [line.drawn for line in lines] == [2, 2, 2]


def test_head_to_head_disciplinary_then_name() -> None:
    tied = [ProjectionRow(1, "Zulu", 9, disciplinary=4),
            ProjectionRow(2, "Alpha", 9, disciplinary=4),
            ProjectionRow(3, "Mid", 9, disciplinary=1)]
    mini = head_to_head_order(tied, [(1, 2, 0, 0), (2, 3, 0, 0), (3, 1, 0, 0)])
    assert [line.team_id for line in mini] == [3, 2, 1]


def test_remaining_counts_in_listed_order() -> None:
    counts = remaining_counts([(1, 2), (1, 3), (2, 4)], [4, 3, 2, 1])
    assert counts == ((4, 1), (3, 1), (2, 2), (1, 2))
    assert remaining_counts([], [7, 8]) == ((7, 0), (8, 0))


def test_strength_of_schedule_exact_average() -> None:
    fixtures = [(1, 2), (3, 1), (2, 4), (1, 2)]
    strength = strength_of_schedule(ROWS, fixtures, 1)
    assert strength.opponents == (2, 3, 2)
    assert strength.total_opponent_points == 78
    assert strength.average_opponent_points == Fraction(26)
    assert (strength.hardest_opponent_id, strength.easiest_opponent_id) == (2, 3)


def test_strength_of_schedule_empty_and_tied_opponents() -> None:
    idle = strength_of_schedule(ROWS, [(2, 3)], 4)
    assert (idle.opponents, idle.average_opponent_points,
            idle.hardest_opponent_id, idle.easiest_opponent_id) == ((), Fraction(0),
                                                                    None, None)
    level = [ProjectionRow(1, "Host", 10), ProjectionRow(5, "Five", 20),
             ProjectionRow(3, "Three", 20)]
    tied = strength_of_schedule(level, [(1, 5), (3, 1)], 1)
    assert (tied.hardest_opponent_id, tied.easiest_opponent_id) == (3, 3)
    assert tied.average_opponent_points == Fraction(20)


@pytest.mark.parametrize(("action", "error_code"), [
    (lambda: magic_number(ROWS, REMAINING, 1, 9), "proj_top_n_range"),
    (lambda: zone_certainty(ROWS, REMAINING, 1, promotion_places=0, relegation_places=1),
     "proj_zone_places"),
    (lambda: zone_certainty(ROWS, REMAINING, 1, promotion_places=2, relegation_places=2),
     "proj_zone_overlap"),
    (lambda: form_window_points(["W"], 0), "proj_window_range"),
    (lambda: form_window_points(["W", "X"], 2), "proj_form_symbol"),
    (lambda: head_to_head_order([ROWS[0]], []), "proj_tied_group"),
    (lambda: head_to_head_order(ROWS[:2], [(1, 2, -1, 0)]), "proj_score_negative"),
    (lambda: head_to_head_order(ROWS[:2], [(1, 1, 0, 0)]), "proj_self_fixture"),
    (lambda: remaining_counts([(1, 9)], [1, 2]), "proj_fixture_unknown"),
    (lambda: remaining_counts([(1, 1)], [1, 2]), "proj_self_fixture"),
    (lambda: remaining_counts([], []), "proj_team_list"),
    (lambda: remaining_counts([], [1, 1]), "proj_team_list"),
    (lambda: strength_of_schedule(ROWS, [], 9), "proj_unknown_team"),
    (lambda: strength_of_schedule(ROWS, [(1, 9)], 1), "proj_fixture_unknown"),
    (lambda: strength_of_schedule(ROWS, [(2, 2)], 1), "proj_self_fixture"),])
def test_outlook_refusal_codes(action, error_code) -> None:
    with pytest.raises(InputError) as error:
        action()
    assert error.value.code == error_code