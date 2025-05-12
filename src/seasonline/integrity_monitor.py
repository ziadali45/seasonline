"""Anti-corruption monitoring engines over stored results.

Only stored rows are judged: final and half-time scores from
``result``, late goals from ``match-event`` minutes, referee
assignments, discipline cases and fixture statuses.  No betting,
declaration or integrity-case row is stored, so boards that need
one say so and take a declared parameter instead of inventing a
register.  Flags are triage prompts with stable codes, never a
finding against a club or official.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _watch_bad


class ResultFact(NamedTuple):
    """One fixture's stored scoreline facts, clubs already named."""

    res_fixture_id: int
    res_division: str
    res_home: str
    res_away: str
    res_on: date
    res_status: str
    res_home_score: int | None = None
    res_away_score: int | None = None
    res_home_half: int | None = None
    res_away_half: int | None = None
    res_late_home_goals: int = 0
    res_late_away_goals: int = 0
    res_result_status: str | None = None


def checked_results(facts: Sequence[ResultFact]) -> tuple[ResultFact, ...]:
    """Result facts in date order, refusing malformed scorelines.

    A half-time score above the final score, or late goals above
    the final score, cannot describe the same match; refusing
    here keeps every pattern board from flagging a data error as
    an integrity signal.  Missing half scores stay missing.
    """
    _watch_bad(not facts, "watch_results_empty", "at least one result fact is required")
    _watch_bad(any(row.res_fixture_id < 1 for row in facts), "watch_fixture_id",
               "result fixture id must be positive")
    _watch_bad(len({row.res_fixture_id for row in facts}) != len(facts),
               "watch_fixture_duplicate", "result fixture ids must be unique")
    _watch_bad(any(not row.res_division.strip() or not row.res_home.strip()
                   or not row.res_away.strip() for row in facts), "watch_names_blank",
               "result division and clubs must be named")
    _watch_bad(any(row.res_home == row.res_away for row in facts), "watch_club_self",
               "a club cannot play itself in a monitored result")
    _watch_bad(any((row.res_home_score is None) != (row.res_away_score is None)
                   for row in facts), "watch_score_partial",
               "a stored scoreline names both scores or neither")
    _watch_bad(any(score is not None and score < 0 for row in facts
                   for score in (row.res_home_score, row.res_away_score,
                                 row.res_home_half, row.res_away_half)),
               "watch_score_negative", "stored scores must not be negative")
    _watch_bad(any(row.res_home_half is not None and row.res_home_score is not None
                   and row.res_home_half > row.res_home_score
                   or row.res_away_half is not None and row.res_away_score is not None
                   and row.res_away_half > row.res_away_score for row in facts),
               "watch_half_above_final", "half-time score cannot exceed the final score")
    _watch_bad(any(row.res_late_home_goals < 0 or row.res_late_away_goals < 0
                   or row.res_home_score is not None
                   and row.res_late_home_goals > row.res_home_score
                   or row.res_away_score is not None
                   and row.res_late_away_goals > row.res_away_score for row in facts),
               "watch_late_goals", "late goals cannot exceed the final score")
    return tuple(sorted(facts, key=lambda row: (row.res_on, row.res_fixture_id)))
