"""Hydration testing completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("HydrationcheckBoard", "HydrationcheckLine", "HydrationcheckRow",
           "HydrationcheckSummary", "hydrationcheck_board", "hydrationcheck_summary")


class HydrationcheckRow(NamedTuple):
    """Declared hydration testing completion against plan facts for one row."""

    hydrationcheck_row_name: str
    hydrationcheck_row_planned_tests: int
    hydrationcheck_row_completed_tests: int


class HydrationcheckLine(NamedTuple):
    """Judged hydration testing completion against plan line for one row."""

    hydrationcheck_line_name: str
    hydrationcheck_line_planned_tests: int
    hydrationcheck_line_completed_tests: int
    hydrationcheck_line_rate_bp: int
    hydrationcheck_line_variance: int
    hydrationcheck_line_verdict: str


class HydrationcheckBoard(NamedTuple):
    """All hydration testing completion against plan lines with the binding row named."""

    hydrationcheck_lines: tuple[HydrationcheckLine, ...]
    hydrationcheck_binding: str
    hydrationcheck_overall_bp: int
    hydrationcheck_total_variance: int


class HydrationcheckSummary(NamedTuple):
    """Headline hydration testing completion against plan summary for operators."""

    hydrationcheck_summary_verdict: str
    hydrationcheck_summary_binding: str
    hydrationcheck_summary_overall_bp: int


def hydrationcheck_board(rows: Sequence[HydrationcheckRow], *,
                   hydrationcheck_floor_bp: int = 10000) -> HydrationcheckBoard:
    """Judge hydration testing completion against plan row by row against the floor."""
    hydrationcheck_judged = judge_board(
        tuple((row.hydrationcheck_row_name, row.hydrationcheck_row_planned_tests,
               row.hydrationcheck_row_completed_tests) for row in rows),
        floor_bp=hydrationcheck_floor_bp,
        verdicts=("hydrationcheck_missed", "hydrationcheck_partial", "hydrationcheck_complete"),
        prefix="hydrationcheck", against_plan=True)
    return HydrationcheckBoard(
        tuple(HydrationcheckLine(*line) for line in hydrationcheck_judged.judged_lines),
        hydrationcheck_judged.judged_binding, hydrationcheck_judged.judged_overall_bp,
        hydrationcheck_judged.judged_total_diff)


def hydrationcheck_summary(board: HydrationcheckBoard, *,
                   hydrationcheck_floor_bp: int = 10000) -> HydrationcheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return HydrationcheckSummary(
        summary_verdict("hydrationcheck", board.hydrationcheck_overall_bp,
                        hydrationcheck_floor_bp),
        board.hydrationcheck_binding, board.hydrationcheck_overall_bp)
