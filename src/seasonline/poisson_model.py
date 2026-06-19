"""Poisson goals model: scoreline probabilities in basis points.

Expected goals are declared in milli-goals (1250 means 1.25).  The
scoreline grid is computed exactly from the Poisson mass function
and truncated at a declared cap; the truncated tail is reported, not
silently folded into the cap scoreline.  Probabilities are basis
points rounded half-up per cell, so a full grid sums to 10000 plus
or minus rounding, with the tail named separately.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Scoreline", "match_probabilities", "poisson_bp")

MAX_EXPECTED_MILLI = 6_000
MAX_CAP = 12


class Scoreline(NamedTuple):
    """One scoreline cell with its basis-point probability."""

    home_goals: int
    away_goals: int
    probability_bp: int


def _check_expected(milli: int, field: str) -> None:
    if isinstance(milli, bool) or not isinstance(milli, int):
        raise RefusalError("poisson_expected_type", f"{field} must be integer milli-goals")
    if not 0 < milli <= MAX_EXPECTED_MILLI:
        raise RefusalError(
            "poisson_expected_range", f"{field} {milli} outside 1..{MAX_EXPECTED_MILLI}")


def poisson_bp(expected_milli: int, goals: int) -> int:
    """P(exactly ``goals``) in basis points for one team's expectation."""
    _check_expected(expected_milli, "expected_milli")
    if isinstance(goals, bool) or not isinstance(goals, int) or goals < 0:
        raise RefusalError("poisson_goals", "goals must be a non-negative integer")
    lam = expected_milli / 1000.0
    mass = math.exp(-lam) * lam ** goals / math.factorial(goals)
    value: int = math.floor(mass * 10_000 + 0.5)
    return value


def _distribution(expected_milli: int, cap: int) -> tuple[list[int], int]:
    cells = [poisson_bp(expected_milli, goals) for goals in range(cap + 1)]
    tail = max(0, 10_000 - sum(cells))
    return cells, tail


def match_probabilities(home_milli: int, away_milli: int,
                        *, cap: int = 8) -> dict[str, object]:
    """Home/draw/away and over/under probabilities with named tails."""
    _check_expected(home_milli, "home_milli")
    _check_expected(away_milli, "away_milli")
    if isinstance(cap, bool) or not isinstance(cap, int) or not 1 <= cap <= MAX_CAP:
        raise RefusalError("poisson_cap_range", f"cap outside 1..{MAX_CAP}")
    home_cells, home_tail = _distribution(home_milli, cap)
    away_cells, away_tail = _distribution(away_milli, cap)
    home_win = draw = away_win = over_25 = both_score = 0
    for home_goals, home_bp in enumerate(home_cells):
        for away_goals, away_bp in enumerate(away_cells):
            joint = home_bp * away_bp // 10_000
            if home_goals > away_goals:
                home_win += joint
            elif home_goals == away_goals:
                draw += joint
            else:
                away_win += joint
            if home_goals + away_goals >= 3:
                over_25 += joint
            if home_goals > 0 and away_goals > 0:
                both_score += joint
    return {"home_win_bp": home_win, "draw_bp": draw, "away_win_bp": away_win,
            "over_25_bp": over_25, "under_25_bp": 10_000 - over_25,
            "both_score_bp": both_score,
            "home_tail_bp": home_tail, "away_tail_bp": away_tail, "cap": cap}
