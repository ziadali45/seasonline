"""Steward radio check completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("RadiocheckBoard", "RadiocheckLine", "RadiocheckRow",
           "RadiocheckSummary", "radiocheck_board", "radiocheck_summary")


class RadiocheckRow(NamedTuple):
    """Declared steward radio check completion against plan facts for one row."""

    radiocheck_row_name: str
    radiocheck_row_planned_checks: int
    radiocheck_row_passed_checks: int


class RadiocheckLine(NamedTuple):
    """Judged steward radio check completion against plan line for one row."""

    radiocheck_line_name: str
    radiocheck_line_planned_checks: int
    radiocheck_line_passed_checks: int
    radiocheck_line_rate_bp: int
    radiocheck_line_variance: int
    radiocheck_line_verdict: str


class RadiocheckBoard(NamedTuple):
    """All steward radio check completion against plan lines with the binding row named."""

    radiocheck_lines: tuple[RadiocheckLine, ...]
    radiocheck_binding: str
    radiocheck_overall_bp: int
    radiocheck_total_variance: int


class RadiocheckSummary(NamedTuple):
    """Headline steward radio check completion against plan summary for operators."""

    radiocheck_summary_verdict: str
    radiocheck_summary_binding: str
    radiocheck_summary_overall_bp: int


def radiocheck_board(rows: Sequence[RadiocheckRow], *,
                   radiocheck_floor_bp: int = 10000) -> RadiocheckBoard:
    """Judge steward radio check completion against plan row by row against the floor."""
    radiocheck_judged = judge_board(
        tuple((row.radiocheck_row_name, row.radiocheck_row_planned_checks,
               row.radiocheck_row_passed_checks) for row in rows),
        floor_bp=radiocheck_floor_bp,
        verdicts=("radiocheck_failed", "radiocheck_partial", "radiocheck_passed"),
        prefix="radiocheck", against_plan=True)
    return RadiocheckBoard(
        tuple(RadiocheckLine(*line) for line in radiocheck_judged.judged_lines),
        radiocheck_judged.judged_binding, radiocheck_judged.judged_overall_bp,
        radiocheck_judged.judged_total_diff)


def radiocheck_summary(board: RadiocheckBoard, *,
                   radiocheck_floor_bp: int = 10000) -> RadiocheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return RadiocheckSummary(
        summary_verdict("radiocheck", board.radiocheck_overall_bp,
                        radiocheck_floor_bp),
        board.radiocheck_binding, board.radiocheck_overall_bp)
