"""Taxi rank marshal cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TaxirankBoard", "TaxirankLine", "TaxirankRow",
           "TaxirankSummary", "taxirank_board", "taxirank_summary")


class TaxirankRow(NamedTuple):
    """Declared taxi rank marshal cover against plan facts for one row."""

    taxirank_row_name: str
    taxirank_row_planned_ranks: int
    taxirank_row_marshalled_ranks: int


class TaxirankLine(NamedTuple):
    """Judged taxi rank marshal cover against plan line for one row."""

    taxirank_line_name: str
    taxirank_line_planned_ranks: int
    taxirank_line_marshalled_ranks: int
    taxirank_line_rate_bp: int
    taxirank_line_variance: int
    taxirank_line_verdict: str


class TaxirankBoard(NamedTuple):
    """All taxi rank marshal cover against plan lines with the binding row named."""

    taxirank_lines: tuple[TaxirankLine, ...]
    taxirank_binding: str
    taxirank_overall_bp: int
    taxirank_total_variance: int


class TaxirankSummary(NamedTuple):
    """Headline taxi rank marshal cover against plan summary for operators."""

    taxirank_summary_verdict: str
    taxirank_summary_binding: str
    taxirank_summary_overall_bp: int


def taxirank_board(rows: Sequence[TaxirankRow], *,
                   taxirank_floor_bp: int = 10000) -> TaxirankBoard:
    """Judge taxi rank marshal cover against plan row by row against the floor."""
    taxirank_judged = judge_board(
        tuple((row.taxirank_row_name, row.taxirank_row_planned_ranks,
               row.taxirank_row_marshalled_ranks) for row in rows),
        floor_bp=taxirank_floor_bp,
        verdicts=("taxirank_dark", "taxirank_thin", "taxirank_ready"),
        prefix="taxirank", against_plan=True)
    return TaxirankBoard(
        tuple(TaxirankLine(*line) for line in taxirank_judged.judged_lines),
        taxirank_judged.judged_binding, taxirank_judged.judged_overall_bp,
        taxirank_judged.judged_total_diff)


def taxirank_summary(board: TaxirankBoard, *,
                   taxirank_floor_bp: int = 10000) -> TaxirankSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TaxirankSummary(
        summary_verdict("taxirank", board.taxirank_overall_bp,
                        taxirank_floor_bp),
        board.taxirank_binding, board.taxirank_overall_bp)
