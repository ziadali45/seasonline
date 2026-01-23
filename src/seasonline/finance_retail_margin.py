"""Retail margin against sales by store.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("RetailmarginBoard", "RetailmarginLine", "RetailmarginRow",
           "RetailmarginSummary", "retailmargin_board", "retailmargin_summary")


class RetailmarginRow(NamedTuple):
    """Declared retail margin against sales by store facts for one row."""

    retailmargin_row_name: str
    retailmargin_row_sales_cents: int
    retailmargin_row_margin_cents: int


class RetailmarginLine(NamedTuple):
    """Judged retail margin against sales by store line for one row."""

    retailmargin_line_name: str
    retailmargin_line_sales_cents: int
    retailmargin_line_margin_cents: int
    retailmargin_line_rate_bp: int
    retailmargin_line_gap_cents: int
    retailmargin_line_verdict: str


class RetailmarginBoard(NamedTuple):
    """All retail margin against sales by store lines with the binding row named."""

    retailmargin_lines: tuple[RetailmarginLine, ...]
    retailmargin_binding: str
    retailmargin_overall_bp: int
    retailmargin_total_gap_cents: int


class RetailmarginSummary(NamedTuple):
    """Headline retail margin against sales by store summary for operators."""

    retailmargin_summary_verdict: str
    retailmargin_summary_binding: str
    retailmargin_summary_overall_bp: int


def retailmargin_board(rows: Sequence[RetailmarginRow], *,
                   retailmargin_floor_bp: int = 5500) -> RetailmarginBoard:
    """Judge retail margin against sales by store row by row against the floor."""
    retailmargin_judged = judge_board(
        tuple((row.retailmargin_row_name, row.retailmargin_row_sales_cents,
               row.retailmargin_row_margin_cents) for row in rows),
        floor_bp=retailmargin_floor_bp,
        verdicts=("retailmargin_closed", "retailmargin_thin", "retailmargin_healthy"),
        prefix="retailmargin")
    return RetailmarginBoard(
        tuple(RetailmarginLine(*line) for line in retailmargin_judged.judged_lines),
        retailmargin_judged.judged_binding, retailmargin_judged.judged_overall_bp,
        retailmargin_judged.judged_total_diff)


def retailmargin_summary(board: RetailmarginBoard, *,
                   retailmargin_floor_bp: int = 5500) -> RetailmarginSummary:
    """Headline verdict: overall rate against the declared floor."""
    return RetailmarginSummary(
        summary_verdict("retailmargin", board.retailmargin_overall_bp,
                        retailmargin_floor_bp),
        board.retailmargin_binding, board.retailmargin_overall_bp)
