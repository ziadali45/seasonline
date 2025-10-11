"""Matchday briefing completeness for volunteer teams.

A briefing is complete only when every declared topic was
covered and attendance reaches the declared share of the
roster; missing topics are named, never averaged into a
percentage alone.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("BriefingBoard", "briefing_board")


class BriefingBoard(NamedTuple):
    """One matchday briefing judged for completeness."""

    briefing_topics_required: int
    briefing_topics_covered: int
    briefing_missing_topics: tuple[str, ...]
    briefing_attendance_bp: int
    briefing_verdict: str


def briefing_board(*, required_topics: Sequence[str],
                   covered_topics: Sequence[str], roster: int,
                   attended: int,
                   min_attendance_bp: int = 8000) -> BriefingBoard:
    """Topic coverage and attendance for one briefing."""
    refuse_empty(required_topics, "briefing_no_topics",
                 "no briefing topics declared")
    refuse_negative("briefing_count_negative", "briefing roster",
                    roster, attended)
    missing = tuple(topic for topic in required_topics
                    if topic not in set(covered_topics))
    attendance_bp = basis_points_of(attended, roster)
    verdict = ("topics_missing" if missing
               else "attendance_low" if attendance_bp < min_attendance_bp
               else "complete")
    return BriefingBoard(len(required_topics),
                         len(required_topics) - len(missing), missing,
                         attendance_bp, verdict)
