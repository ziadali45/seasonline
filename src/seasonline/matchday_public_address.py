"""Public address zone cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PacoverBoard", "PacoverLine", "PacoverRow",
           "PacoverSummary", "pacover_board", "pacover_summary")


class PacoverRow(NamedTuple):
    """Declared public address zone cover against plan facts for one row."""

    pacover_row_name: str
    pacover_row_planned_zones: int
    pacover_row_working_zones: int


class PacoverLine(NamedTuple):
    """Judged public address zone cover against plan line for one row."""

    pacover_line_name: str
    pacover_line_planned_zones: int
    pacover_line_working_zones: int
    pacover_line_rate_bp: int
    pacover_line_variance: int
    pacover_line_verdict: str


class PacoverBoard(NamedTuple):
    """All public address zone cover against plan lines with the binding row named."""

    pacover_lines: tuple[PacoverLine, ...]
    pacover_binding: str
    pacover_overall_bp: int
    pacover_total_variance: int


class PacoverSummary(NamedTuple):
    """Headline public address zone cover against plan summary for operators."""

    pacover_summary_verdict: str
    pacover_summary_binding: str
    pacover_summary_overall_bp: int


def pacover_board(rows: Sequence[PacoverRow], *,
                   pacover_floor_bp: int = 10000) -> PacoverBoard:
    """Judge public address zone cover against plan row by row against the floor."""
    pacover_judged = judge_board(
        tuple((row.pacover_row_name, row.pacover_row_planned_zones,
               row.pacover_row_working_zones) for row in rows),
        floor_bp=pacover_floor_bp,
        verdicts=("pacover_silent", "pacover_thin", "pacover_live"),
        prefix="pacover", against_plan=True)
    return PacoverBoard(
        tuple(PacoverLine(*line) for line in pacover_judged.judged_lines),
        pacover_judged.judged_binding, pacover_judged.judged_overall_bp,
        pacover_judged.judged_total_diff)


def pacover_summary(board: PacoverBoard, *,
                   pacover_floor_bp: int = 10000) -> PacoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PacoverSummary(
        summary_verdict("pacover", board.pacover_overall_bp,
                        pacover_floor_bp),
        board.pacover_binding, board.pacover_overall_bp)
