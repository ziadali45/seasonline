"""Player screening completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ScreeningcoverBoard", "ScreeningcoverLine", "ScreeningcoverRow",
           "ScreeningcoverSummary", "screeningcover_board", "screeningcover_summary")


class ScreeningcoverRow(NamedTuple):
    """Declared player screening completion against plan facts for one row."""

    screeningcover_row_name: str
    screeningcover_row_planned_screenings: int
    screeningcover_row_completed_screenings: int


class ScreeningcoverLine(NamedTuple):
    """Judged player screening completion against plan line for one row."""

    screeningcover_line_name: str
    screeningcover_line_planned_screenings: int
    screeningcover_line_completed_screenings: int
    screeningcover_line_rate_bp: int
    screeningcover_line_variance: int
    screeningcover_line_verdict: str


class ScreeningcoverBoard(NamedTuple):
    """All player screening completion against plan lines with the binding row named."""

    screeningcover_lines: tuple[ScreeningcoverLine, ...]
    screeningcover_binding: str
    screeningcover_overall_bp: int
    screeningcover_total_variance: int


class ScreeningcoverSummary(NamedTuple):
    """Headline player screening completion against plan summary for operators."""

    screeningcover_summary_verdict: str
    screeningcover_summary_binding: str
    screeningcover_summary_overall_bp: int


def screeningcover_board(rows: Sequence[ScreeningcoverRow], *,
                   screeningcover_floor_bp: int = 10000) -> ScreeningcoverBoard:
    """Judge player screening completion against plan row by row against the floor."""
    screeningcover_judged = judge_board(
        tuple((row.screeningcover_row_name, row.screeningcover_row_planned_screenings,
               row.screeningcover_row_completed_screenings) for row in rows),
        floor_bp=screeningcover_floor_bp,
        verdicts=("screeningcover_missed", "screeningcover_partial", "screeningcover_complete"),
        prefix="screeningcover", against_plan=True)
    return ScreeningcoverBoard(
        tuple(ScreeningcoverLine(*line) for line in screeningcover_judged.judged_lines),
        screeningcover_judged.judged_binding, screeningcover_judged.judged_overall_bp,
        screeningcover_judged.judged_total_diff)


def screeningcover_summary(board: ScreeningcoverBoard, *,
                   screeningcover_floor_bp: int = 10000) -> ScreeningcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ScreeningcoverSummary(
        summary_verdict("screeningcover", board.screeningcover_overall_bp,
                        screeningcover_floor_bp),
        board.screeningcover_binding, board.screeningcover_overall_bp)
