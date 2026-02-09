"""Cycle parking bay provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CyclebayBoard", "CyclebayLine", "CyclebayRow",
           "CyclebaySummary", "cyclebay_board", "cyclebay_summary")


class CyclebayRow(NamedTuple):
    """Declared cycle parking bay provision against plan facts for one row."""

    cyclebay_row_name: str
    cyclebay_row_planned_bays: int
    cyclebay_row_opened_bays: int


class CyclebayLine(NamedTuple):
    """Judged cycle parking bay provision against plan line for one row."""

    cyclebay_line_name: str
    cyclebay_line_planned_bays: int
    cyclebay_line_opened_bays: int
    cyclebay_line_rate_bp: int
    cyclebay_line_variance: int
    cyclebay_line_verdict: str


class CyclebayBoard(NamedTuple):
    """All cycle parking bay provision against plan lines with the binding row named."""

    cyclebay_lines: tuple[CyclebayLine, ...]
    cyclebay_binding: str
    cyclebay_overall_bp: int
    cyclebay_total_variance: int


class CyclebaySummary(NamedTuple):
    """Headline cycle parking bay provision against plan summary for operators."""

    cyclebay_summary_verdict: str
    cyclebay_summary_binding: str
    cyclebay_summary_overall_bp: int


def cyclebay_board(rows: Sequence[CyclebayRow], *,
                   cyclebay_floor_bp: int = 10000) -> CyclebayBoard:
    """Judge cycle parking bay provision against plan row by row against the floor."""
    cyclebay_judged = judge_board(
        tuple((row.cyclebay_row_name, row.cyclebay_row_planned_bays,
               row.cyclebay_row_opened_bays) for row in rows),
        floor_bp=cyclebay_floor_bp,
        verdicts=("cyclebay_shut", "cyclebay_short", "cyclebay_open"),
        prefix="cyclebay", against_plan=True)
    return CyclebayBoard(
        tuple(CyclebayLine(*line) for line in cyclebay_judged.judged_lines),
        cyclebay_judged.judged_binding, cyclebay_judged.judged_overall_bp,
        cyclebay_judged.judged_total_diff)


def cyclebay_summary(board: CyclebayBoard, *,
                   cyclebay_floor_bp: int = 10000) -> CyclebaySummary:
    """Headline verdict: overall rate against the declared floor."""
    return CyclebaySummary(
        summary_verdict("cyclebay", board.cyclebay_overall_bp,
                        cyclebay_floor_bp),
        board.cyclebay_binding, board.cyclebay_overall_bp)
