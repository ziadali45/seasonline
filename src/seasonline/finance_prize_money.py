"""Prize money cover against published fund.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PrizecoverBoard", "PrizecoverLine", "PrizecoverRow",
           "PrizecoverSummary", "prizecover_board", "prizecover_summary")


class PrizecoverRow(NamedTuple):
    """Declared prize money cover against published fund facts for one row."""

    prizecover_row_name: str
    prizecover_row_fund_cents: int
    prizecover_row_reserved_cents: int


class PrizecoverLine(NamedTuple):
    """Judged prize money cover against published fund line for one row."""

    prizecover_line_name: str
    prizecover_line_fund_cents: int
    prizecover_line_reserved_cents: int
    prizecover_line_rate_bp: int
    prizecover_line_gap_cents: int
    prizecover_line_verdict: str


class PrizecoverBoard(NamedTuple):
    """All prize money cover against published fund lines with the binding row named."""

    prizecover_lines: tuple[PrizecoverLine, ...]
    prizecover_binding: str
    prizecover_overall_bp: int
    prizecover_total_gap_cents: int


class PrizecoverSummary(NamedTuple):
    """Headline prize money cover against published fund summary for operators."""

    prizecover_summary_verdict: str
    prizecover_summary_binding: str
    prizecover_summary_overall_bp: int


def prizecover_board(rows: Sequence[PrizecoverRow], *,
                   prizecover_floor_bp: int = 9500) -> PrizecoverBoard:
    """Judge prize money cover against published fund row by row against the floor."""
    prizecover_judged = judge_board(
        tuple((row.prizecover_row_name, row.prizecover_row_fund_cents,
               row.prizecover_row_reserved_cents) for row in rows),
        floor_bp=prizecover_floor_bp,
        verdicts=("prizecover_unfunded", "prizecover_partial", "prizecover_funded"),
        prefix="prizecover")
    return PrizecoverBoard(
        tuple(PrizecoverLine(*line) for line in prizecover_judged.judged_lines),
        prizecover_judged.judged_binding, prizecover_judged.judged_overall_bp,
        prizecover_judged.judged_total_diff)


def prizecover_summary(board: PrizecoverBoard, *,
                   prizecover_floor_bp: int = 9500) -> PrizecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PrizecoverSummary(
        summary_verdict("prizecover", board.prizecover_overall_bp,
                        prizecover_floor_bp),
        board.prizecover_binding, board.prizecover_overall_bp)
