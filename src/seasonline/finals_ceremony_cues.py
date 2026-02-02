"""Finals ceremony cue timing against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CueclockBoard", "CueclockLine", "CueclockRow",
           "CueclockSummary", "cueclock_board", "cueclock_summary")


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
    cueclock_judged = judge_board(
        tuple((row.cueclock_row_name, row.cueclock_row_planned_minutes,
               row.cueclock_row_actual_minutes) for row in rows),
        floor_bp=cueclock_floor_bp,
        verdicts=("cueclock_early", "cueclock_drifting", "cueclock_on_cue"),
        prefix="cueclock", against_plan=True)
    return CueclockBoard(
        tuple(CueclockLine(*line) for line in cueclock_judged.judged_lines),
        cueclock_judged.judged_binding, cueclock_judged.judged_overall_bp,
        cueclock_judged.judged_total_diff)


def cueclock_summary(board: CueclockBoard, *,
                   cueclock_floor_bp: int = 10000) -> CueclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CueclockSummary(
        summary_verdict("cueclock", board.cueclock_overall_bp,
                        cueclock_floor_bp),
        board.cueclock_binding, board.cueclock_overall_bp)
