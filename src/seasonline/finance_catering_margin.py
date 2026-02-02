"""Catering margin against sales by outlet.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CateringmarginBoard", "CateringmarginLine", "CateringmarginRow",
           "CateringmarginSummary", "cateringmargin_board", "cateringmargin_summary")


class CateringmarginRow(NamedTuple):
    """Declared catering margin against sales by outlet facts for one row."""

    cateringmargin_row_name: str
    cateringmargin_row_sales_cents: int
    cateringmargin_row_margin_cents: int


class CateringmarginLine(NamedTuple):
    """Judged catering margin against sales by outlet line for one row."""

    cateringmargin_line_name: str
    cateringmargin_line_sales_cents: int
    cateringmargin_line_margin_cents: int
    cateringmargin_line_rate_bp: int
    cateringmargin_line_gap_cents: int
    cateringmargin_line_verdict: str


class CateringmarginBoard(NamedTuple):
    """All catering margin against sales by outlet lines with the binding row named."""

    cateringmargin_lines: tuple[CateringmarginLine, ...]
    cateringmargin_binding: str
    cateringmargin_overall_bp: int
    cateringmargin_total_gap_cents: int


class CateringmarginSummary(NamedTuple):
    """Headline catering margin against sales by outlet summary for operators."""

    cateringmargin_summary_verdict: str
    cateringmargin_summary_binding: str
    cateringmargin_summary_overall_bp: int


def cateringmargin_board(rows: Sequence[CateringmarginRow], *,
                   cateringmargin_floor_bp: int = 6000) -> CateringmarginBoard:
    """Judge catering margin against sales by outlet row by row against the floor."""
    cateringmargin_judged = judge_board(
        tuple((row.cateringmargin_row_name, row.cateringmargin_row_sales_cents,
               row.cateringmargin_row_margin_cents) for row in rows),
        floor_bp=cateringmargin_floor_bp,
        verdicts=("cateringmargin_closed", "cateringmargin_thin", "cateringmargin_healthy"),
        prefix="cateringmargin")
    return CateringmarginBoard(
        tuple(CateringmarginLine(*line) for line in cateringmargin_judged.judged_lines),
        cateringmargin_judged.judged_binding, cateringmargin_judged.judged_overall_bp,
        cateringmargin_judged.judged_total_diff)


def cateringmargin_summary(board: CateringmarginBoard, *,
                   cateringmargin_floor_bp: int = 6000) -> CateringmarginSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CateringmarginSummary(
        summary_verdict("cateringmargin", board.cateringmargin_overall_bp,
                        cateringmargin_floor_bp),
        board.cateringmargin_binding, board.cateringmargin_overall_bp)
