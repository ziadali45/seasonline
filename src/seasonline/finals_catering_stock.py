"""Finals catering stock cover by outlet.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CaterstockBoard", "CaterstockLine", "CaterstockRow",
           "CaterstockSummary", "caterstock_board", "caterstock_summary")


class CaterstockRow(NamedTuple):
    """Declared finals catering stock cover by outlet facts for one row."""

    caterstock_row_name: str
    caterstock_row_demand_cents: int
    caterstock_row_stocked_cents: int


class CaterstockLine(NamedTuple):
    """Judged finals catering stock cover by outlet line for one row."""

    caterstock_line_name: str
    caterstock_line_demand_cents: int
    caterstock_line_stocked_cents: int
    caterstock_line_rate_bp: int
    caterstock_line_gap_cents: int
    caterstock_line_verdict: str


class CaterstockBoard(NamedTuple):
    """All finals catering stock cover by outlet lines with the binding row named."""

    caterstock_lines: tuple[CaterstockLine, ...]
    caterstock_binding: str
    caterstock_overall_bp: int
    caterstock_total_gap_cents: int


class CaterstockSummary(NamedTuple):
    """Headline finals catering stock cover by outlet summary for operators."""

    caterstock_summary_verdict: str
    caterstock_summary_binding: str
    caterstock_summary_overall_bp: int


def caterstock_board(rows: Sequence[CaterstockRow], *,
                   caterstock_floor_bp: int = 9000) -> CaterstockBoard:
    """Judge finals catering stock cover by outlet row by row against the floor."""
    caterstock_judged = judge_board(
        tuple((row.caterstock_row_name, row.caterstock_row_demand_cents,
               row.caterstock_row_stocked_cents) for row in rows),
        floor_bp=caterstock_floor_bp,
        verdicts=("caterstock_empty", "caterstock_short", "caterstock_stocked"),
        prefix="caterstock")
    return CaterstockBoard(
        tuple(CaterstockLine(*line) for line in caterstock_judged.judged_lines),
        caterstock_judged.judged_binding, caterstock_judged.judged_overall_bp,
        caterstock_judged.judged_total_diff)


def caterstock_summary(board: CaterstockBoard, *,
                   caterstock_floor_bp: int = 9000) -> CaterstockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CaterstockSummary(
        summary_verdict("caterstock", board.caterstock_overall_bp,
                        caterstock_floor_bp),
        board.caterstock_binding, board.caterstock_overall_bp)
