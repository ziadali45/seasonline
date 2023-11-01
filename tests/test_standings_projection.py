"""Exact-value tests for points ranges and top-N certainty bounds."""

import pytest

from seasonline.standings_projection import (
    ProjectionRow,
    ProjectionScoring,
    can_finish_above,
    guaranteed_above,
    points_needed_to_guarantee_above,
    points_range,
    projection_table,
    top_n_status,
)
from tests.factories import assert_refusals

ROWS = [ProjectionRow(1, "Alpha", 30, played=20, difference=18, scored=40),
        ProjectionRow(2, "Beta", 27, played=19, difference=12, scored=35),
        ProjectionRow(3, "Gamma", 24, played=19, difference=4, scored=28),
        ProjectionRow(4, "Delta", 10, played=20, difference=-22, scored=12)]
REMAINING = {1: 2, 2: 3, 3: 3, 4: 2}


@pytest.mark.parametrize(("index", "left", "minimum", "maximum"), [
    (0, 2, 30, 36), (1, 3, 27, 36), (2, 3, 24, 33), (3, 2, 10, 16),
    (0, 0, 30, 30),])
def test_points_range_intervals(index, left, minimum, maximum) -> None:
    span = points_range(ROWS[index], left)
    assert (span.minimum, span.maximum, span.current, span.remaining) == (
        minimum, maximum, ROWS[index].points, left)


def test_points_range_custom_and_penalty_scoring() -> None:
    two_point = ProjectionScoring(win=2, draw=1, loss=0)
    assert points_range(ROWS[1], 3, two_point).maximum == 33
    penalty = ProjectionScoring(win=3, draw=1, loss=-1)
    assert points_range(ROWS[1], 3, penalty).minimum == 24


def test_projection_table_order_and_names() -> None:
    table = projection_table(ROWS, REMAINING)
    assert [(span.team_id, span.name, span.maximum) for span in table] == [
        (1, "Alpha", 36), (2, "Beta", 36), (3, "Gamma", 33), (4, "Delta", 16)]


@pytest.mark.parametrize(("chaser", "rival", "own", "theirs", "needed", "possible"), [
    (0, 1, 2, 3, 7, False), (1, 0, 3, 2, 10, False), (2, 3, 3, 2, 0, True),
    (3, 2, 2, 3, 24, False), (0, 3, 2, 2, 0, True),])
def test_points_needed_against_rival_ceiling(chaser, rival, own, theirs, needed, possible) -> None:
    verdict = points_needed_to_guarantee_above(
        ROWS[chaser], ROWS[rival], own_remaining=own, rival_remaining=theirs)
    assert (verdict.points_needed, verdict.achievable, verdict.max_gain) == (
        needed, possible, own * 3)
    assert (verdict.team_id, verdict.rival_id) == (ROWS[chaser].team_id,
                                                  ROWS[rival].team_id)


@pytest.mark.parametrize(("chaser", "rival", "left", "expected"), [
    (0, 3, 2, True), (0, 1, 3, False), (2, 3, 2, True), (1, 0, 2, False),])
def test_guaranteed_above_uses_rival_ceiling(chaser, rival, left, expected) -> None:
    assert guaranteed_above(ROWS[chaser], ROWS[rival], left) is expected


@pytest.mark.parametrize(("pursuer", "target", "games", "possible"), [
    (1, 0, 3, True), (3, 2, 2, False), (2, 0, 3, True), (2, 1, 1, False),])
def test_can_finish_above_needs_strictly_more(pursuer, target, games, possible) -> None:
    # Gamma winning one reaches 27, level with Beta: not strictly above.
    assert can_finish_above(ROWS[pursuer], ROWS[target], games) is possible


@pytest.mark.parametrize(("team", "top_n", "clinched", "eliminated", "threats", "ahead"), [
    (1, 2, False, False, (2, 3), ()),
    (1, 3, True, False, (2, 3), ()),
    (1, 1, False, False, (2, 3), ()),
    (2, 3, True, False, (1, 3), ()),
    (4, 2, False, True, (1, 2, 3), (1, 2, 3)),
    (4, 4, True, False, (1, 2, 3), (1, 2, 3)),
    (3, 4, True, False, (1, 2), ()),])
def test_top_n_certainty_bounds(team, top_n, clinched, eliminated, threats, ahead) -> None:
    status = top_n_status(ROWS, REMAINING, team, top_n)
    assert (status.clinched, status.eliminated) == (clinched, eliminated)
    assert (status.threats, status.guaranteed_ahead) == (threats, ahead)


def test_top_n_sealed_champion_and_hopeless_tail() -> None:
    rows = [ProjectionRow(1, "Runaway", 50), ProjectionRow(2, "Chaser", 30),
            ProjectionRow(3, "Tail", 5)]
    left = {1: 1, 2: 2, 3: 1}
    champion = top_n_status(rows, left, 1, 1)
    assert (champion.clinched, champion.threats) == (True, ())
    tail = top_n_status(rows, left, 3, 2)
    assert (tail.eliminated, tail.guaranteed_ahead) == (True, (1, 2))


def test_projection_refusal_codes() -> None:
    assert_refusals([(lambda: ProjectionScoring(win=1, draw=1), "proj_scoring_order"),
        (lambda: ProjectionScoring(win=3, draw=0, loss=1), "proj_scoring_order"),
        (lambda: ProjectionRow(1, "  ", 10), "proj_name_blank"),
        (lambda: ProjectionRow(1, "Bad", 10, played=-1), "proj_count_negative"),
        (lambda: ProjectionRow(1, "Bad", 10, scored=-2), "proj_count_negative"),
        (lambda: points_range(ROWS[0], -1), "proj_remaining_negative"),
        (lambda: projection_table([], {}), "proj_no_teams"),
        (lambda: projection_table([ROWS[0], ROWS[0]], {1: 1}), "proj_duplicate_team"),
        (lambda: projection_table(ROWS, {1: 1, 2: 1, 3: 1}), "proj_remaining_missing"),
        (lambda: projection_table(ROWS, {**REMAINING, 9: 1}), "proj_remaining_unknown"),
        (lambda: projection_table(ROWS, {**REMAINING, 4: -1}), "proj_remaining_negative"),
        (lambda: points_needed_to_guarantee_above(ROWS[0], ROWS[0], own_remaining=1,
                                                  rival_remaining=1), "proj_self_rival"),
        (lambda: guaranteed_above(ROWS[1], ROWS[1], 1), "proj_self_rival"),
        (lambda: can_finish_above(ROWS[2], ROWS[2], 1), "proj_self_rival"),
        (lambda: top_n_status(ROWS, REMAINING, 1, 0), "proj_top_n_range"),
        (lambda: top_n_status(ROWS, REMAINING, 1, 5), "proj_top_n_range"),
    (lambda: top_n_status(ROWS, REMAINING, 9, 2), "proj_unknown_team"), ])


def test_rank_bounds_intervals_for_each_side() -> None:
    from seasonline.standings_projection import rank_bounds

    # Alpha 30 (2 left: 30-36), Beta 27 (27-36), Gamma 24 (24-33),
    # Delta 10 (10-16).  Nobody is guaranteed ahead of Alpha/Beta/Gamma;
    # Delta cannot catch any minimum, so its interval collapses to 4th.
    expected = {1: (1, 3, (2, 3), ()), 2: (1, 3, (1, 3), ()),
                3: (1, 3, (1, 2), ()), 4: (4, 4, (1, 2, 3), (1, 2, 3))}
    for team_id, (best, worst, threats, ahead) in expected.items():
        bounds = rank_bounds(ROWS, REMAINING, team_id)
        assert (bounds.best_position, bounds.worst_position) == (best, worst)
        assert (bounds.threats, bounds.guaranteed_ahead) == (threats, ahead)
        assert bounds.position_locked is (best == worst)


def test_rank_bounds_locked_champion_and_unknown_team() -> None:
    from seasonline.standings_projection import rank_bounds

    rows = [ProjectionRow(1, "Runaway", 50), ProjectionRow(2, "Chaser", 30),
            ProjectionRow(3, "Tail", 5)]
    left = {1: 1, 2: 2, 3: 1}
    champion = rank_bounds(rows, left, 1)
    assert (champion.best_position, champion.worst_position,
            champion.position_locked) == (1, 1, True)
    chaser = rank_bounds(rows, left, 2)
    assert (chaser.best_position, chaser.worst_position) == (2, 2)
    assert_refusals([(lambda: rank_bounds(rows, left, 9), "proj_unknown_team"),
                     (lambda: rank_bounds(rows, {1: 1}, 1),
                      "proj_remaining_missing")])
