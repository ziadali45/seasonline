"""Utility cost against budget by site.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("UtilitycoverBoard", "UtilitycoverLine", "UtilitycoverRow",
           "UtilitycoverSummary", "utilitycover_board", "utilitycover_summary")


class UtilitycoverRow(NamedTuple):
    """Declared utility cost against budget by site facts for one row."""

    utilitycover_row_name: str
    utilitycover_row_budget_cents: int
    utilitycover_row_spent_cents: int


class UtilitycoverLine(NamedTuple):
    """Judged utility cost against budget by site line for one row."""

    utilitycover_line_name: str
    utilitycover_line_budget_cents: int
    utilitycover_line_spent_cents: int
    utilitycover_line_rate_bp: int
    utilitycover_line_gap_cents: int
    utilitycover_line_verdict: str


class UtilitycoverBoard(NamedTuple):
    """All utility cost against budget by site lines with the binding row named."""

    utilitycover_lines: tuple[UtilitycoverLine, ...]
    utilitycover_binding: str
    utilitycover_overall_bp: int
    utilitycover_total_gap_cents: int


class UtilitycoverSummary(NamedTuple):
    """Headline utility cost against budget by site summary for operators."""

    utilitycover_summary_verdict: str
    utilitycover_summary_binding: str
    utilitycover_summary_overall_bp: int


def utilitycover_board(rows: Sequence[UtilitycoverRow], *,
                   utilitycover_floor_bp: int = 9000) -> UtilitycoverBoard:
    """Judge utility cost against budget by site row by row against the floor."""
    utilitycover_judged = judge_board(
        tuple((row.utilitycover_row_name, row.utilitycover_row_budget_cents,
               row.utilitycover_row_spent_cents) for row in rows),
        floor_bp=utilitycover_floor_bp,
        verdicts=("utilitycover_unmetered", "utilitycover_over", "utilitycover_within"),
        prefix="utilitycover")
    return UtilitycoverBoard(
        tuple(UtilitycoverLine(*line) for line in utilitycover_judged.judged_lines),
        utilitycover_judged.judged_binding, utilitycover_judged.judged_overall_bp,
        utilitycover_judged.judged_total_diff)


def utilitycover_summary(board: UtilitycoverBoard, *,
                   utilitycover_floor_bp: int = 9000) -> UtilitycoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return UtilitycoverSummary(
        summary_verdict("utilitycover", board.utilitycover_overall_bp,
                        utilitycover_floor_bp),
        board.utilitycover_binding, board.utilitycover_overall_bp)
