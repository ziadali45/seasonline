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
    "expected_bp",
    "seed_table",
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
    return math.floor(10_000.0 / (1.0 + 10.0 ** (-diff)) + 0.5)
