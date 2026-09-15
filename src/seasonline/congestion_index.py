"""Fixture congestion: rolling load windows per team.

Kickoff days are declared as integer day numbers.  For each team
the engine finds the densest rolling window (matches inside any
declared span), the shortest rest between consecutive matches, and
a congestion score combining matches-per-window with short-rest
count.  League fairness is the spread between the most and least
congested team, so a calendar that quietly loads one club is named
with the window that proves it.
"""

from __future__ import annotations

from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Congestion", "congestion_report", "densest_window",
           "rest_days", "team_congestion")


class Congestion(NamedTuple):
    """One team's congestion picture over the declared calendar."""

    team_id: int
    matches: int
    densest_count: int
    densest_start_day: int
    shortest_rest_days: int | None
    short_rests: int
    score: int


def _check_days(days: tuple[int, ...]) -> tuple[int, ...]:
    if not days:
        raise RefusalError("congestion_no_matches", "no match days declared")
    if any(isinstance(day, bool) or not isinstance(day, int) for day in days):
        raise RefusalError("congestion_day_type", "match days are integers")
    return tuple(sorted(days))


def densest_window(days: tuple[int, ...], *, span_days: int) -> tuple[int, int]:
    """Most matches inside any span; returns (count, window start)."""
    if span_days <= 0:
        raise RefusalError("congestion_span", "span must be positive")
    ordered = _check_days(days)
    best_count, best_start, left = 1, ordered[0], 0
    for right, day in enumerate(ordered):
        while day - ordered[left] >= span_days:
            left += 1
        count = right - left + 1
        if count > best_count:
            best_count, best_start = count, ordered[left]
    return best_count, best_start


def rest_days(days: tuple[int, ...]) -> tuple[int, ...]:
    """Gaps between consecutive match days, in calendar order."""
    ordered = _check_days(days)
    return tuple(later - earlier
                 for earlier, later in pairwise(ordered))


def team_congestion(team_id: int, days: tuple[int, ...], *,
                    span_days: int = 14, short_rest_days: int = 4) -> Congestion:
    """Score one team: densest window weighted, short rests added."""
    if short_rest_days <= 0:
        raise RefusalError("congestion_short_rest", "short-rest threshold positive")
    ordered = _check_days(days)
    count, start = densest_window(ordered, span_days=span_days)
    gaps = rest_days(ordered)
    short = sum(1 for gap in gaps if gap < short_rest_days)
    score = count * 100 + short * 25 + max(0, len(ordered) - 38)
    return Congestion(team_id, len(ordered), count, start,
                      min(gaps) if gaps else None, short, score)


def congestion_report(calendars: dict[int, tuple[int, ...]], *,
                      span_days: int = 14,
                      short_rest_days: int = 4) -> dict[str, object]:
    """League congestion: ranked teams and the fairness spread."""
    if not calendars:
        raise RefusalError("congestion_no_teams", "no team calendars declared")
    rows = [team_congestion(team_id, days, span_days=span_days,
                            short_rest_days=short_rest_days)
            for team_id, days in sorted(calendars.items())]
    ranked = sorted(rows, key=lambda row: (-row.score, row.team_id))
    spread = ranked[0].score - ranked[-1].score
    return {"ranked": tuple(ranked), "spread": spread,
            "most_congested": ranked[0].team_id,
            "least_congested": ranked[-1].team_id,
            "teams": len(rows)}
