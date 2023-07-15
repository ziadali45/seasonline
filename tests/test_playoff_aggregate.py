"""Exact-value tests for two-leg aggregates and comeback requirements."""

from collections.abc import Callable

import pytest

from seasonline.errors import InputError
from seasonline.playoff_aggregate import (
    AggregateOutcome,
    Leg,
    aggregate_outcome,
    comeback_requirement,
)
from tests.factories import refused

HOME_WIN = [Leg("Alpha", "Beta", 2, 0), Leg("Beta", "Alpha", 1, 0)]
AWAY_WIN = [Leg("Alpha", "Beta", 1, 1), Leg("Beta", "Alpha", 0, 0)]
LEVEL_TIE = [Leg("Alpha", "Beta", 0, 0), Leg("Beta", "Alpha", 0, 0)]


def test_aggregate_winner_over_two_legs() -> None:
    outcome = aggregate_outcome("Alpha", "Beta", HOME_WIN)
    assert outcome == AggregateOutcome("Alpha", 2, 1, 0, 0, "aggregate", None)


def test_away_goals_decide_level_aggregate() -> None:
    level = aggregate_outcome("Alpha", "Beta", AWAY_WIN)
    assert level.winner == "Beta"
    assert (level.team_a_goals, level.team_b_goals) == (1, 1)
    assert (level.away_goals_a, level.away_goals_b, level.decided_by) == (0, 1, "away_goals")


def test_away_goals_rule_off_sends_level_tie_to_extra_time() -> None:
    off = aggregate_outcome("Alpha", "Beta", AWAY_WIN, away_goals_rule=False)
    assert (off.winner, off.decided_by, off.next_step) == (None, "undecided", "extra_time")


def test_neutral_single_leg_ignores_away_goals() -> None:
    drawn = aggregate_outcome("Alpha", "Beta", [Leg("Alpha", "Beta", 2, 2)],
                              neutral_venue=True)
    assert (drawn.winner, drawn.next_step, drawn.away_goals_b) == (None, "extra_time", 2)
    settled = aggregate_outcome("Alpha", "Beta", [Leg("Alpha", "Beta", 3, 2)],
                                neutral_venue=True)  # venue side is nominal only
    assert (settled.winner, settled.decided_by) == ("Alpha", "aggregate")


def test_single_leg_at_home_also_ignores_away_goals() -> None:
    one_leg = aggregate_outcome("Alpha", "Beta", [Leg("Alpha", "Beta", 1, 1)])
    assert (one_leg.winner, one_leg.next_step) == (None, "extra_time")


def test_extra_time_aggregate_decides_and_counts_in_tallies() -> None:
    legs = [Leg("Alpha", "Beta", 1, 0), Leg("Beta", "Alpha", 1, 0)]
    outcome = aggregate_outcome("Alpha", "Beta", legs, extra_time=(1, 0))
    assert outcome == AggregateOutcome("Alpha", 2, 1, 1, 0, "extra_time", None)


def test_away_goal_in_extra_time_decides_level_tie() -> None:
    outcome = aggregate_outcome("Alpha", "Beta", LEVEL_TIE, extra_time=(1, 1))
    assert (outcome.winner, outcome.decided_by) == ("Alpha", "away_goals_after_extra_time")
    assert (outcome.away_goals_a, outcome.away_goals_b) == (1, 0)


def test_penalties_are_the_last_ladder_step() -> None:
    pending = aggregate_outcome("Alpha", "Beta", LEVEL_TIE, extra_time=(0, 0))
    assert (pending.winner, pending.next_step) == (None, "penalties")
    shootout = aggregate_outcome("Alpha", "Beta", LEVEL_TIE, extra_time=(0, 0),
                                 penalties=(4, 2))
    assert (shootout.winner, shootout.decided_by) == ("Alpha", "penalties")
    reverse = aggregate_outcome("Alpha", "Beta", LEVEL_TIE, extra_time=(2, 2),
                                away_goals_rule=False, penalties=(3, 5))
    assert (reverse.winner, reverse.team_a_goals, reverse.team_b_goals) == ("Beta", 2, 2)


def test_comeback_scenarios_with_away_goals() -> None:
    need = comeback_requirement("Alpha", "Beta", Leg("Alpha", "Beta", 0, 2),
                                second_leg_home="Beta")
    assert (need.aggregate_deficit, need.already_level_or_ahead) == (2, False)
    assert (need.first_leg_away_goals_team, need.first_leg_away_goals_opponent) == (0, 2)
    # 2-0 forces extra time, 3-0 wins; conceding once, 3-1 wins on away
    # goals, so no extra-time scoreline exists in that scenario.
    assert need.scenarios == ((0, 2, 3), (1, None, 3), (2, None, 4), (3, None, 5))


def test_comeback_scenarios_without_away_goals() -> None:
    without_away = comeback_requirement("Alpha", "Beta", Leg("Alpha", "Beta", 0, 2),
                                        second_leg_home="Beta", away_goals_rule=False,
                                        max_opponent_goals=2)
    assert without_away.scenarios == ((0, 2, 3), (1, 3, 4), (2, 4, 5))


def test_comeback_when_already_ahead_on_away_goals() -> None:
    need = comeback_requirement("Alpha", "Beta", Leg("Beta", "Alpha", 1, 2),
                                second_leg_home="Alpha")
    assert (need.aggregate_deficit, need.already_level_or_ahead) == (-1, True)
    assert need.scenarios == ((0, None, 0), (1, None, 0), (2, 1, 2), (3, None, 3))


@pytest.mark.parametrize(("code", "call"), [
    ("team_blank", lambda: aggregate_outcome(" ", "Beta", HOME_WIN)),
    ("tie_same_team", lambda: aggregate_outcome("Alpha", "Alpha", HOME_WIN)),
    ("tie_leg_count", lambda: aggregate_outcome("Alpha", "Beta", [])),
    ("neutral_two_legs", lambda: aggregate_outcome("Alpha", "Beta", HOME_WIN,
                                                    neutral_venue=True)),
    ("leg_teams", lambda: aggregate_outcome("Alpha", "Beta", [Leg("Alpha", "Gamma", 1, 0)])),
    ("goals_negative", lambda: aggregate_outcome("Alpha", "Beta", [Leg("Alpha", "Beta", -1, 0)])),
    ("leg_venues", lambda: aggregate_outcome("Alpha", "Beta",
                                             [Leg("Alpha", "Beta", 1, 0),
                                              Leg("Alpha", "Beta", 0, 1)])),
    ("penalties_tied", lambda: aggregate_outcome("Alpha", "Beta", LEVEL_TIE,
                                                  extra_time=(0, 0), penalties=(3, 3))),
    ("tiebreak_not_needed", lambda: aggregate_outcome("Alpha", "Beta", HOME_WIN,
                                                      penalties=(4, 2))),
    ("penalties_before_extra_time", lambda: aggregate_outcome("Alpha", "Beta", LEVEL_TIE,
                                                              penalties=(5, 3))),
    ("penalties_not_needed", lambda: aggregate_outcome(
        "Alpha", "Beta", [Leg("Alpha", "Beta", 1, 0), Leg("Beta", "Alpha", 1, 0)],
        extra_time=(1, 0), penalties=(4, 2))),
    ("shootout_not_needed", lambda: aggregate_outcome("Alpha", "Beta", LEVEL_TIE,
                                                      extra_time=(1, 1), penalties=(4, 2))),
    ("comeback_leg_teams", lambda: comeback_requirement(
        "Alpha", "Beta", Leg("Alpha", "Gamma", 0, 1), second_leg_home="Gamma")),
    ("comeback_venue", lambda: comeback_requirement(
        "Alpha", "Beta", Leg("Alpha", "Beta", 0, 2), second_leg_home="Alpha")),
    ("comeback_scenarios", lambda: comeback_requirement(
        "Alpha", "Beta", Leg("Alpha", "Beta", 0, 2), second_leg_home="Beta",
        max_opponent_goals=11))])
def test_aggregate_refusal_codes(code: str, call: Callable[[], object]) -> None:
    with refused(code, InputError):
        call()
