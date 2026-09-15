"""Seeded Monte Carlo season simulation from expected goals.

Every fixture declares home/away expected goals in milli-goals.
A run draws scorelines from the Poisson distribution with a seeded
generator, so the same seed and fixture list always produce the
same table distribution -- simulations are evidence, not weather.
Outputs are basis-point probabilities for title, top-four and
relegation places plus mean points, all integer arithmetic after
the draw.
"""

from __future__ import annotations

import math
import random
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.poisson_model import MAX_EXPECTED_MILLI

__all__ = ("SimFixture", "TeamOutlook", "simulate_season")

MAX_RUNS = 20_000


class SimFixture(NamedTuple):
    """One remaining fixture with declared expectations."""

    home_team_id: int
    away_team_id: int
    home_milli: int
    away_milli: int


class TeamOutlook(NamedTuple):
    """Simulated fate of one team across all runs."""

    team_id: int
    title_bp: int
    top_four_bp: int
    relegation_bp: int
    mean_points_milli: int
    best_position: int
    worst_position: int


def _draw_goals(rng: random.Random, milli: int) -> int:
    """Knuth Poisson draw; expectations are capped so this stays short."""
    limit = math.exp(-milli / 1000.0)
    goals = 0
    product = rng.random()
    while product > limit:
        goals += 1
        product *= rng.random()
    return goals


def _validate(fixtures: tuple[SimFixture, ...],
              starting_points: tuple[tuple[int, int], ...]) -> tuple[int, ...]:
    if not fixtures:
        raise RefusalError("sim_no_fixtures", "no fixtures declared")
    teams: set[int] = set()
    for fixture in fixtures:
        if fixture.home_team_id == fixture.away_team_id:
            raise RefusalError("sim_same_team", "a team cannot play itself")
        for milli in (fixture.home_milli, fixture.away_milli):
            if isinstance(milli, bool) or not isinstance(milli, int) \
                    or not 0 < milli <= MAX_EXPECTED_MILLI:
                raise RefusalError("sim_expected_range", "expected goals out of range")
        teams.update((fixture.home_team_id, fixture.away_team_id))
    for team_id, points in starting_points:
        if team_id not in teams:
            raise RefusalError("sim_unknown_team", f"points for undeclared {team_id}")
        if points < 0:
            raise RefusalError("sim_points_negative", "starting points are negative")
    if len(teams) < 2:
        raise RefusalError("sim_no_teams", "a season needs at least two teams")
    return tuple(sorted(teams))


def simulate_season(fixtures: tuple[SimFixture, ...], *,
                    starting_points: tuple[tuple[int, int], ...] = (),
                    runs: int = 1_000, seed: int = 1,
                    relegation_places: int = 3) -> tuple[TeamOutlook, ...]:
    """Simulate the remaining fixtures ``runs`` times from ``seed``.

    Table order is points, then goal difference, then goals for,
    then team id -- the same deterministic chain every run, so tied
    probabilities never depend on dictionary order.
    """
    if isinstance(runs, bool) or not isinstance(runs, int) \
            or not 1 <= runs <= MAX_RUNS:
        raise RefusalError("sim_runs_range", f"runs outside 1..{MAX_RUNS}")
    teams = _validate(fixtures, starting_points)
    if not 0 <= relegation_places < len(teams):
        raise RefusalError("sim_relegation_range", "relegation places out of range")
    base = dict(starting_points)
    rng = random.Random(seed)
    title = dict.fromkeys(teams, 0)
    top_four = dict.fromkeys(teams, 0)
    relegated = dict.fromkeys(teams, 0)
    points_total = dict.fromkeys(teams, 0)
    best = {team: len(teams) for team in teams}
    worst = dict.fromkeys(teams, 1)
    for _run in range(runs):
        points = {team: base.get(team, 0) for team in teams}
        difference = dict.fromkeys(teams, 0)
        scored = dict.fromkeys(teams, 0)
        for fixture in fixtures:
            home_goals = _draw_goals(rng, fixture.home_milli)
            away_goals = _draw_goals(rng, fixture.away_milli)
            scored[fixture.home_team_id] += home_goals
            scored[fixture.away_team_id] += away_goals
            difference[fixture.home_team_id] += home_goals - away_goals
            difference[fixture.away_team_id] += away_goals - home_goals
            if home_goals > away_goals:
                points[fixture.home_team_id] += 3
            elif home_goals == away_goals:
                points[fixture.home_team_id] += 1
                points[fixture.away_team_id] += 1
            else:
                points[fixture.away_team_id] += 3
        order = sorted(teams, key=lambda t: (-points[t], -difference[t],
                                             -scored[t], t))
        for position, team in enumerate(order, start=1):
            points_total[team] += points[team]
            best[team] = min(best[team], position)
            worst[team] = max(worst[team], position)
            if position == 1:
                title[team] += 1
            if position <= 4:
                top_four[team] += 1
            if position > len(teams) - relegation_places:
                relegated[team] += 1
    return tuple(
        TeamOutlook(team, title[team] * 10_000 // runs,
                    top_four[team] * 10_000 // runs,
                    relegated[team] * 10_000 // runs,
                    points_total[team] * 1_000 // runs,
                    best[team], worst[team])
        for team in teams)
