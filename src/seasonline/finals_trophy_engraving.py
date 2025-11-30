"""Trophy engraving turnaround against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("EngraveclockBoard", "EngraveclockLine", "EngraveclockRow", "EngraveclockSummary",
           "engraveclock_board", "engraveclock_summary")


class EngraveclockRow(NamedTuple):
    """Declared trophy engraving turnaround against plan facts for one row."""

    engraveclock_row_name: str
    engraveclock_row_planned_minutes: int
    engraveclock_row_actual_minutes: int


class EngraveclockLine(NamedTuple):
    """Judged trophy engraving turnaround against plan line for one row."""

    engraveclock_line_name: str
    engraveclock_line_planned_minutes: int
    engraveclock_line_actual_minutes: int
    engraveclock_line_rate_bp: int
    engraveclock_line_variance: int
    engraveclock_line_verdict: str


class EngraveclockBoard(NamedTuple):
    """All trophy engraving turnaround against plan lines with the binding row named."""

    engraveclock_lines: tuple[EngraveclockLine, ...]
    engraveclock_binding: str
    engraveclock_overall_bp: int
    engraveclock_total_variance: int


class EngraveclockSummary(NamedTuple):
    """Headline trophy engraving turnaround against plan summary for operators."""

    engraveclock_summary_verdict: str
    engraveclock_summary_binding: str
    engraveclock_summary_overall_bp: int


def engraveclock_board(rows: Sequence[EngraveclockRow], *,
                   engraveclock_floor_bp: int = 10000) -> EngraveclockBoard:
    """Judge trophy engraving turnaround against plan row by row against the floor."""
    refuse_empty(rows, "engraveclock_no_rows", "no engraveclock rows declared")
    refuse_range(engraveclock_floor_bp, 0, 10000, "engraveclock_floor_range",
                 "engraveclock floor", " basis points")
    judged: list[EngraveclockLine] = []
    for row in rows:
        refuse_negative("engraveclock_count_negative",
                        f"engraveclock row {row.engraveclock_row_name!r}",
                        row.engraveclock_row_planned_minutes, row.engraveclock_row_actual_minutes)
        engraveclock_rate = basis_points_of(row.engraveclock_row_actual_minutes,
                                        row.engraveclock_row_planned_minutes)
        engraveclock_diff = (row.engraveclock_row_actual_minutes
                         - row.engraveclock_row_planned_minutes)
        engraveclock_verdict = ("engraveclock_early" if engraveclock_diff < 0
                            else "engraveclock_late" if engraveclock_diff > 0
                            else "engraveclock_ready")
        judged.append(EngraveclockLine(row.engraveclock_row_name,
                                row.engraveclock_row_planned_minutes,
                                row.engraveclock_row_actual_minutes, engraveclock_rate,
                                engraveclock_diff, engraveclock_verdict))
    engraveclock_binding_line = max(
        judged, key=lambda line: line.engraveclock_line_variance)
    engraveclock_overall = basis_points_of(
        sum(row.engraveclock_row_actual_minutes for row in rows),
        sum(row.engraveclock_row_planned_minutes for row in rows))
    return EngraveclockBoard(tuple(judged),
                       engraveclock_binding_line.engraveclock_line_name,
                       engraveclock_overall,
                       sum(line.engraveclock_line_variance for line in judged))


def engraveclock_summary(board: EngraveclockBoard) -> EngraveclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    engraveclock_headline = ("engraveclock_summary_strong"
                         if board.engraveclock_overall_bp >= 10000
                         else "engraveclock_summary_watch")
    return EngraveclockSummary(engraveclock_headline, board.engraveclock_binding,
                        board.engraveclock_overall_bp)
