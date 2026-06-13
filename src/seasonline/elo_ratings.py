"""Elo ratings for league teams, computed from played results.

Ratings are stored as integer milli-points so every update is exact
and reproducible: the expected score is a basis-point integer, the
K-factor scales with competition weight and goal margin, home
advantage is an explicit parameter, and a season boundary regresses
every rating toward the league mean by a declared fraction.  No
float ever reaches a stored rating; the only transcendental step is
the logistic expectation, rounded half-up to basis points once.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "EloConfig",
    "EloResult",
    "EloTable",
    "apply_result",
    "apply_results",
    "expected_bp",
    "rating_movement",
    "regress_to_mean",
    "seed_table",
    "strength_band",
)

BASE_RATING = 1_500_000
MIN_RATING = 800_000
MAX_RATING = 2_600_000


@dataclass(frozen=True, slots=True)
class EloConfig:
    """Declared parameters; every field is validated on use."""

    k_factor: int = 32_000
    home_advantage: int = 65_000
    margin_weight_bp: int = 2_500
    regression_bp: int = 2_500
    provisional_matches: int = 10
    provisional_multiplier_bp: int = 20_000

    def validate(self) -> None:
        bounds = (
            ("k_factor", self.k_factor, 1, 200_000),
            ("home_advantage", self.home_advantage, 0, 400_000),
            ("margin_weight_bp", self.margin_weight_bp, 0, 10_000),
            ("regression_bp", self.regression_bp, 0, 10_000),
            ("provisional_matches", self.provisional_matches, 0, 100),
            ("provisional_multiplier_bp", self.provisional_multiplier_bp,
             10_000, 40_000),
        )
        for name, value, low, high in bounds:
            if isinstance(value, bool) or not isinstance(value, int):
                raise RefusalError("elo_config_type", f"{name} must be an integer")
            if not low <= value <= high:
                raise RefusalError(
                    "elo_config_range", f"{name} {value} outside {low}..{high}")


class EloResult(NamedTuple):
    """One played result feeding the table."""

    home_team_id: int
    away_team_id: int
    home_goals: int
    away_goals: int
    neutral_venue: bool = False
    weight_bp: int = 10_000


class EloTable(NamedTuple):
    """Ratings and match counts keyed by team id, both immutable."""

    ratings: tuple[tuple[int, int], ...]
    played: tuple[tuple[int, int], ...]

    def rating_of(self, team_id: int) -> int:
        for known, rating in self.ratings:
            if known == team_id:
                return rating
        raise RefusalError("elo_unknown_team", f"team {team_id} is not seeded")

    def played_of(self, team_id: int) -> int:
        for known, count in self.played:
            if known == team_id:
                return count
        raise RefusalError("elo_unknown_team", f"team {team_id} is not seeded")

    def ranked(self) -> tuple[tuple[int, int], ...]:
        """Team ids with ratings, strongest first, id breaking ties."""
        return tuple(sorted(self.ratings, key=lambda row: (-row[1], row[0])))


def seed_table(team_ids: tuple[int, ...],
               ratings: tuple[tuple[int, int], ...] = ()) -> EloTable:
    """Seed every team at the base rating unless one is declared."""
    if not team_ids:
        raise RefusalError("elo_no_teams", "no teams declared")
    if len(set(team_ids)) != len(team_ids):
        raise RefusalError("elo_duplicate_team", "team ids must be unique")
    declared = dict(ratings)
    unknown = sorted(set(declared) - set(team_ids))
    if unknown:
        raise RefusalError("elo_unknown_team", f"ratings for unseeded {unknown}")
    rows = []
    for team_id in sorted(team_ids):
        if isinstance(team_id, bool) or not isinstance(team_id, int) or team_id <= 0:
            raise RefusalError("elo_team_id", f"team id {team_id!r} is not positive")
        rating = declared.get(team_id, BASE_RATING)
        if not MIN_RATING <= rating <= MAX_RATING:
            raise RefusalError(
                "elo_rating_range", f"rating {rating} outside the stored band")
        rows.append((team_id, rating))
    return EloTable(tuple(rows), tuple((team_id, 0) for team_id in sorted(team_ids)))


def expected_bp(rating: int, opponent: int) -> int:
    """Expected score in basis points for ``rating`` against ``opponent``."""
    diff = (rating - opponent) / 400_000.0
    value: int = math.floor(10_000.0 / (1.0 + 10.0 ** (-diff)) + 0.5)
    return value


def _clamp(rating: int) -> int:
    return max(MIN_RATING, min(MAX_RATING, rating))


def _margin_multiplier_bp(goal_diff: int, config: EloConfig) -> int:
    """Each extra goal beyond the first adds the declared weight."""
    extra = max(0, abs(goal_diff) - 1)
    return 10_000 + extra * config.margin_weight_bp


def _k_for(played: int, config: EloConfig) -> int:
    if played < config.provisional_matches:
        return config.k_factor * config.provisional_multiplier_bp // 10_000
    return config.k_factor


def apply_result(table: EloTable, result: EloResult,
                 config: EloConfig | None = None) -> EloTable:
    """Apply one result; ratings move zero-sum before clamping.

    The home expectation includes home advantage unless the venue is
    neutral.  Actual score is 10000/5000/0 basis points.  Each side
    moves by its own K (provisional teams move faster), scaled by
    margin and competition weight, rounded half away from zero via
    integer arithmetic on the signed numerator.
    """
    cfg = config or EloConfig()
    cfg.validate()
    if result.home_team_id == result.away_team_id:
        raise RefusalError("elo_same_team", "a team cannot play itself")
    for goals in (result.home_goals, result.away_goals):
        if isinstance(goals, bool) or not isinstance(goals, int) or goals < 0:
            raise RefusalError("elo_goals", "goals must be non-negative integers")
    if not 0 < result.weight_bp <= 40_000:
        raise RefusalError("elo_weight_range", "weight_bp outside 1..40000")
    home_rating = table.rating_of(result.home_team_id)
    away_rating = table.rating_of(result.away_team_id)
    advantage = 0 if result.neutral_venue else cfg.home_advantage
    home_expected = expected_bp(home_rating + advantage, away_rating)
    if result.home_goals > result.away_goals:
        home_actual = 10_000
    elif result.home_goals == result.away_goals:
        home_actual = 5_000
    else:
        home_actual = 0
    margin_bp = _margin_multiplier_bp(result.home_goals - result.away_goals, cfg)

    def move(played: int, actual: int, expected: int) -> int:
        numerator = (_k_for(played, cfg) * (actual - expected)
                     * margin_bp * result.weight_bp)
        denominator = 10_000 * 10_000 * 10_000
        # Round half away from zero on the signed numerator.
        if numerator >= 0:
            return (numerator + denominator // 2) // denominator
        return -((-numerator + denominator // 2) // denominator)

    home_move = move(table.played_of(result.home_team_id),
                     home_actual, home_expected)
    away_move = move(table.played_of(result.away_team_id),
                     10_000 - home_actual, 10_000 - home_expected)
    ratings = dict(table.ratings)
    played = dict(table.played)
    ratings[result.home_team_id] = _clamp(home_rating + home_move)
    ratings[result.away_team_id] = _clamp(away_rating + away_move)
    played[result.home_team_id] += 1
    played[result.away_team_id] += 1
    return EloTable(tuple(sorted(ratings.items())),
                    tuple(sorted(played.items())))


def regress_to_mean(table: EloTable,
                    config: EloConfig | None = None) -> EloTable:
    """Season boundary: pull every rating toward the league mean.

    The mean is the pooled average rounded half-up; each rating keeps
    ``10000 - regression_bp`` of its distance from that mean, rounded
    half away from zero, and match counts reset so provisional
    weighting applies again in the new season.
    """
    cfg = config or EloConfig()
    cfg.validate()
    total = sum(rating for _team, rating in table.ratings)
    count = len(table.ratings)
    mean = (total + count // 2) // count
    keep_bp = 10_000 - cfg.regression_bp
    rows = []
    for team_id, rating in table.ratings:
        distance = rating - mean
        kept = (abs(distance) * keep_bp + 5_000) // 10_000
        regressed = mean + kept if distance >= 0 else mean - kept
        rows.append((team_id, _clamp(regressed)))
    return EloTable(tuple(rows), tuple((team_id, 0) for team_id, _r in rows))


def apply_results(table: EloTable, results: tuple[EloResult, ...],
                  config: EloConfig | None = None) -> EloTable:
    """Apply results in declared order; order is part of the record."""
    current = table
    for result in results:
        current = apply_result(current, result, config)
    return current


def rating_movement(before: EloTable, after: EloTable) -> tuple[tuple[int, int], ...]:
    """Signed movement per team, largest gain first, id breaking ties."""
    if {team for team, _r in before.ratings} != {team for team, _r in after.ratings}:
        raise RefusalError("elo_table_mismatch", "tables seed different teams")
    moves = tuple((team, after.rating_of(team) - rating)
                  for team, rating in before.ratings)
    return tuple(sorted(moves, key=lambda row: (-row[1], row[0])))


def strength_band(rating: int) -> str:
    """Named band for a stored rating, boundaries inclusive below."""
    if not MIN_RATING <= rating <= MAX_RATING:
        raise RefusalError("elo_rating_range", f"rating {rating} outside the band")
    for floor, name in ((2_000_000, "elite"), (1_800_000, "strong"),
                        (1_600_000, "above_average"), (1_400_000, "average"),
                        (1_200_000, "below_average")):
        if rating >= floor:
            return name
    return "developing"
