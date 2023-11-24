"""Two-leg tie arithmetic: aggregates, away goals and comeback maths.

Deterministic and side-effect free.  Ties the rules cannot separate are
reported undecided with the next ladder step named, never coin-tossed.
The shared refusal helpers live here; ``playoff_paths`` imports them so
each rule has exactly one home across the playoff modules.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import InputError


class Leg(NamedTuple):
    """One played leg; the home side is the venue side, not a seed."""

    home_team: str
    away_team: str
    home_goals: int
    away_goals: int

class AggregateOutcome(NamedTuple):
    """Tie result; goal tallies include extra time when it was played."""

    winner: str | None
    team_a_goals: int
    team_b_goals: int
    away_goals_a: int
    away_goals_b: int
    decided_by: str
    next_step: str | None

class ComebackRequirement(NamedTuple):
    """Return-leg needs; scenarios are (opponent goals, for extra time, for win)."""

    team: str
    opponent: str
    aggregate_deficit: int
    first_leg_away_goals_team: int
    first_leg_away_goals_opponent: int
    scenarios: tuple[tuple[int, int | None, int | None], ...]
    already_level_or_ahead: bool

def _refuse(condition: bool, code: str, message: str) -> None:
    if condition:
        raise InputError(code, message)

def _named(value: str, label: str) -> str:
    _refuse(not value.strip(), "team_blank", f"{label} must name a team")
    return value.strip()

def score_pair(first: int | None, second: int | None,
               label: str) -> tuple[int, int] | None:
    """Both scores of a pair or neither; a half-recorded leg refuses."""
    _refuse((first is None) != (second is None), f"{label}_pair",
            f"{label} needs both team scores or neither")
    return None if first is None or second is None else (first, second)


def _outcome(winner: str | None, tallies: tuple[int, int, int, int],
             decided: str, nxt: str | None) -> AggregateOutcome:
    return AggregateOutcome(winner, *tallies, decided, nxt)

def aggregate_outcome(team_a: str, team_b: str, legs: Sequence[Leg], *,
                      away_goals_rule: bool = True, neutral_venue: bool = False,
                      extra_time: tuple[int, int] | None = None,
                      penalties: tuple[int, int] | None = None) -> AggregateOutcome:
    """Decide a one- or two-leg tie through the full decision ladder.

    Order: aggregate, away goals (two legs only, never neutral venue),
    extra time, away goals including extra time, then penalties.  A later
    step supplied when an earlier one decided the tie is refused, so a
    recorded shootout never overrides an aggregate result.  ``extra_time``
    and ``penalties`` are ``(team_a, team_b)``; extra time is hosted by the
    last leg's home side.
    """
    side_a, side_b = _named(team_a, "team_a"), _named(team_b, "team_b")
    _refuse(side_a == side_b, "tie_same_team", "a tie needs two different teams")
    _refuse(not 1 <= len(legs) <= 2, "tie_leg_count", f"one or two legs, got {len(legs)}")
    _refuse(neutral_venue and len(legs) == 2, "neutral_two_legs", "neutral ties are one leg")
    for position, leg in enumerate(legs):
        _refuse({leg.home_team, leg.away_team} != {side_a, side_b}, "leg_teams",
                f"leg {position + 1} must be {side_a} against {side_b}")
        _refuse(min(leg.home_goals, leg.away_goals) < 0, "goals_negative",
                f"leg {position + 1} goals must not be negative")
    _refuse(len(legs) == 2 and legs[0].home_team == legs[1].home_team,
            "leg_venues", "the second leg must swap the home side")
    for label, tally in (("extra_time", extra_time), ("penalties", penalties)):
        _refuse(tally is not None and min(tally) < 0, "goals_negative",
                f"{label} goals must not be negative")
    _refuse(penalties is not None and penalties[0] == penalties[1],
            "penalties_tied", "a shootout cannot finish level")
    agg_a = sum(x.home_goals if x.home_team == side_a else x.away_goals for x in legs)
    agg_b = sum(x.home_goals if x.home_team == side_b else x.away_goals for x in legs)
    away_a = sum(x.away_goals for x in legs if x.away_team == side_a)
    away_b = sum(x.away_goals for x in legs if x.away_team == side_b)
    tallies = (agg_a, agg_b, away_a, away_b)
    away_counts = away_goals_rule and len(legs) == 2 and not neutral_venue
    if agg_a != agg_b or (away_counts and away_a != away_b):
        _refuse(extra_time is not None or penalties is not None,
                "tiebreak_not_needed", "the tie was decided before extra time")
        if agg_a != agg_b:
            return _outcome(side_a if agg_a > agg_b else side_b, tallies, "aggregate", None)
        return _outcome(side_a if away_a > away_b else side_b, tallies, "away_goals", None)
    if extra_time is None:
        _refuse(penalties is not None, "penalties_before_extra_time",
                "extra time precedes penalties")
        return _outcome(None, tallies, "undecided", "extra_time")
    host = legs[-1].home_team
    et_away_a = away_a + (extra_time[0] if host == side_b else 0)
    et_away_b = away_b + (extra_time[1] if host == side_a else 0)
    et_tallies = (agg_a + extra_time[0], agg_b + extra_time[1], et_away_a, et_away_b)
    if et_tallies[0] != et_tallies[1]:
        _refuse(penalties is not None, "penalties_not_needed", "extra time decided the tie")
        return _outcome(side_a if et_tallies[0] > et_tallies[1] else side_b,
                        et_tallies, "extra_time", None)
    if away_counts and et_away_a != et_away_b:
        _refuse(penalties is not None, "shootout_not_needed",
                "away goals after extra time decided the tie")
        return _outcome(side_a if et_away_a > et_away_b else side_b,
                        et_tallies, "away_goals_after_extra_time", None)
    if penalties is None:
        return _outcome(None, et_tallies, "undecided", "penalties")
    return _outcome(side_a if penalties[0] > penalties[1] else side_b,
                    et_tallies, "penalties", None)

def comeback_requirement(team: str, opponent: str, first_leg: Leg, *,
                         second_leg_home: str, away_goals_rule: bool = True,
                         max_opponent_goals: int = 3) -> ComebackRequirement:
    """Second-leg goals ``team`` needs, per opponent-goals scenario.

    For each opponent tally 0..``max_opponent_goals`` the smallest team
    tally forcing extra time and the smallest winning outright are found
    by exhaustive check, so away-goals cases (winning 3-1 after losing
    0-2 at home) fall out of the rules, not a margin shortcut.
    """
    side, rival = _named(team, "team"), _named(opponent, "opponent")
    _refuse({first_leg.home_team, first_leg.away_team} != {side, rival},
            "comeback_leg_teams", "the first leg must involve both teams")
    _refuse(second_leg_home != first_leg.away_team, "comeback_venue",
            "the second leg is hosted by the first leg's away side")
    _refuse(not 0 <= max_opponent_goals <= 10, "comeback_scenarios",
            "max_opponent_goals must lie in 0..10")
    _refuse(min(first_leg.home_goals, first_leg.away_goals) < 0,
            "goals_negative", "first leg goals must not be negative")
    team_first = first_leg.home_goals if first_leg.home_team == side else first_leg.away_goals
    rival_first = first_leg.home_goals if first_leg.home_team == rival else first_leg.away_goals
    team_away_first = first_leg.away_goals if first_leg.away_team == side else 0
    rival_away_first = first_leg.away_goals if first_leg.away_team == rival else 0
    team_away_second = second_leg_home == rival
    deficit = rival_first - team_first
    scenarios: list[tuple[int, int | None, int | None]] = []
    for conceded in range(max_opponent_goals + 1):
        forcing: int | None = None
        winning: int | None = None
        for scored in range(max(deficit, 0) + conceded + 4):
            agg_team, agg_rival = team_first + scored, rival_first + conceded
            away_team = team_away_first + (scored if team_away_second else 0)
            away_rival = rival_away_first + (0 if team_away_second else conceded)
            if agg_team > agg_rival or (agg_team == agg_rival and away_goals_rule
                                        and away_team > away_rival):
                winning = scored if winning is None else winning
            if agg_team == agg_rival and (away_team == away_rival or not away_goals_rule):
                forcing = scored if forcing is None else forcing
        scenarios.append((conceded, forcing, winning))
    return ComebackRequirement(side, rival, deficit, team_away_first, rival_away_first,
                               tuple(scenarios), deficit <= 0)
