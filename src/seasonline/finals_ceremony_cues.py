"""Finals ceremony cue timing against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CueclockBoard", "CueclockLine", "CueclockRow", "CueclockSummary",
           "cueclock_board", "cueclock_summary")


class CueclockRow(NamedTuple):
    """Declared finals ceremony cue timing against plan facts for one row."""

    cueclock_row_name: str
    cueclock_row_planned_minutes: int
    cueclock_row_actual_minutes: int


class CueclockLine(NamedTuple):
    """Judged finals ceremony cue timing against plan line for one row."""

    cueclock_line_name: str
    cueclock_line_planned_minutes: int
    cueclock_line_actual_minutes: int
    cueclock_line_rate_bp: int
    cueclock_line_variance: int
    cueclock_line_verdict: str


class CueclockBoard(NamedTuple):
    """All finals ceremony cue timing against plan lines with the binding row named."""

    cueclock_lines: tuple[CueclockLine, ...]
    cueclock_binding: str
    cueclock_overall_bp: int
    cueclock_total_variance: int


class CueclockSummary(NamedTuple):
    """Headline finals ceremony cue timing against plan summary for operators."""

    cueclock_summary_verdict: str
    cueclock_summary_binding: str
    cueclock_summary_overall_bp: int


def cueclock_board(rows: Sequence[CueclockRow], *,
                   cueclock_floor_bp: int = 10000) -> CueclockBoard:
    """Judge finals ceremony cue timing against plan row by row against the floor."""
    refuse_empty(rows, "cueclock_no_rows", "no cueclock rows declared")
    refuse_range(cueclock_floor_bp, 0, 10000, "cueclock_floor_range",
                 "cueclock floor", " basis points")
    judged: list[CueclockLine] = []
    for row in rows:
        refuse_negative("cueclock_count_negative",
                        f"cueclock row {row.cueclock_row_name!r}",
                        row.cueclock_row_planned_minutes, row.cueclock_row_actual_minutes)
        cueclock_rate = basis_points_of(row.cueclock_row_actual_minutes,
                                        row.cueclock_row_planned_minutes)
        cueclock_diff = row.cueclock_row_actual_minutes - row.cueclock_row_planned_minutes
        cueclock_verdict = ("cueclock_early" if cueclock_diff < 0
                            else "cueclock_drifting" if cueclock_diff > 0
                            else "cueclock_on_cue")
        judged.append(CueclockLine(row.cueclock_row_name,
                                row.cueclock_row_planned_minutes,
                                row.cueclock_row_actual_minutes, cueclock_rate,
                                cueclock_diff, cueclock_verdict))
    cueclock_binding_line = max(
        judged, key=lambda line: line.cueclock_line_variance)
    cueclock_overall = basis_points_of(
        sum(row.cueclock_row_actual_minutes for row in rows),
        sum(row.cueclock_row_planned_minutes for row in rows))
    return CueclockBoard(tuple(judged),
                       cueclock_binding_line.cueclock_line_name,
                       cueclock_overall,
                       sum(line.cueclock_line_variance for line in judged))


def cueclock_summary(board: CueclockBoard) -> CueclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    cueclock_headline = ("cueclock_summary_strong"
                         if board.cueclock_overall_bp >= 10000
                         else "cueclock_summary_watch")
    return CueclockSummary(cueclock_headline, board.cueclock_binding,
                        board.cueclock_overall_bp)
