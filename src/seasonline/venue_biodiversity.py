"""Venue biodiversity actions: habitat, planting, monitoring.

Declared biodiversity actions are judged on completion and
monitoring: planting without a monitoring plan reads as
unverified, and overdue actions are named with days overdue
against the declared season plan.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty

__all__ = ("BiodiversityAction", "BiodiversityBoard",
           "BiodiversityLine", "biodiversity_board")


class BiodiversityAction(NamedTuple):
    """One declared biodiversity action at a venue."""

    bio_action: str
    bio_due_on: date
    bio_completed_on: date | None
    bio_monitoring_declared: bool


class BiodiversityLine(NamedTuple):
    """Completion verdict for one action."""

    bio_line_action: str
    bio_line_days_overdue: int
    bio_line_verdict: str


class BiodiversityBoard(NamedTuple):
    """All actions with overdue and unverified counts."""

    bio_lines: tuple[BiodiversityLine, ...]
    bio_overdue: int
    bio_unverified: int


def biodiversity_board(actions: Sequence[BiodiversityAction], *,
                       as_of: date) -> BiodiversityBoard:
    """Biodiversity action completion and monitoring."""
    refuse_empty(actions, "biodiversity_no_actions",
                 "no biodiversity actions declared")
    lines: list[BiodiversityLine] = []
    overdue = unverified = 0
    for action in actions:
        if action.bio_completed_on is not None:
            days_overdue = max(
                0, (action.bio_completed_on - action.bio_due_on).days)
            verdict = ("completed_unmonitored"
                       if not action.bio_monitoring_declared
                       else "completed_late" if days_overdue
                       else "completed")
        else:
            days_overdue = max(0, (as_of - action.bio_due_on).days)
            verdict = "overdue" if days_overdue else "scheduled"
        overdue += verdict == "overdue"
        unverified += verdict == "completed_unmonitored"
        lines.append(BiodiversityLine(action.bio_action, days_overdue,
                                      verdict))
    lines.sort(key=lambda line: -line.bio_line_days_overdue)
    return BiodiversityBoard(tuple(lines), overdue, unverified)
