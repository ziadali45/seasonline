"""Historical ticket price against wage index.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PricehistoryBoard", "PricehistoryLine", "PricehistoryRow",
           "PricehistorySummary", "pricehistory_board", "pricehistory_summary")


class PricehistoryRow(NamedTuple):
    """Declared historical ticket price against wage index facts for one row."""

    pricehistory_row_name: str
    pricehistory_row_wage_index_cents: int
    pricehistory_row_ticket_cents: int


class PricehistoryLine(NamedTuple):
    """Judged historical ticket price against wage index line for one row."""

    pricehistory_line_name: str
    pricehistory_line_wage_index_cents: int
    pricehistory_line_ticket_cents: int
    pricehistory_line_rate_bp: int
    pricehistory_line_gap_cents: int
    pricehistory_line_verdict: str


class PricehistoryBoard(NamedTuple):
    """All historical ticket price against wage index lines with the binding row named."""

    pricehistory_lines: tuple[PricehistoryLine, ...]
    pricehistory_binding: str
    pricehistory_overall_bp: int
    pricehistory_total_gap_cents: int


class PricehistorySummary(NamedTuple):
    """Headline historical ticket price against wage index summary for operators."""

    pricehistory_summary_verdict: str
    pricehistory_summary_binding: str
    pricehistory_summary_overall_bp: int


def pricehistory_board(rows: Sequence[PricehistoryRow], *,
                   pricehistory_floor_bp: int = 6000) -> PricehistoryBoard:
    """Judge historical ticket price against wage index row by row against the floor."""
    pricehistory_judged = judge_board(
        tuple((row.pricehistory_row_name, row.pricehistory_row_wage_index_cents,
               row.pricehistory_row_ticket_cents) for row in rows),
        floor_bp=pricehistory_floor_bp,
        verdicts=("pricehistory_free", "pricehistory_dear", "pricehistory_fair"),
        prefix="pricehistory")
    return PricehistoryBoard(
        tuple(PricehistoryLine(*line) for line in pricehistory_judged.judged_lines),
        pricehistory_judged.judged_binding, pricehistory_judged.judged_overall_bp,
        pricehistory_judged.judged_total_diff)


def pricehistory_summary(board: PricehistoryBoard, *,
                   pricehistory_floor_bp: int = 6000) -> PricehistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    return PricehistorySummary(
        summary_verdict("pricehistory", board.pricehistory_overall_bp,
                        pricehistory_floor_bp),
        board.pricehistory_binding, board.pricehistory_overall_bp)
