"""Debt service cover by facility.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DebtcoverBoard", "DebtcoverLine", "DebtcoverRow",
           "DebtcoverSummary", "debtcover_board", "debtcover_summary")


class DebtcoverRow(NamedTuple):
    """Declared debt service cover by facility facts for one row."""

    debtcover_row_name: str
    debtcover_row_due_cents: int
    debtcover_row_paid_cents: int


class DebtcoverLine(NamedTuple):
    """Judged debt service cover by facility line for one row."""

    debtcover_line_name: str
    debtcover_line_due_cents: int
    debtcover_line_paid_cents: int
    debtcover_line_rate_bp: int
    debtcover_line_gap_cents: int
    debtcover_line_verdict: str


class DebtcoverBoard(NamedTuple):
    """All debt service cover by facility lines with the binding row named."""

    debtcover_lines: tuple[DebtcoverLine, ...]
    debtcover_binding: str
    debtcover_overall_bp: int
    debtcover_total_gap_cents: int


class DebtcoverSummary(NamedTuple):
    """Headline debt service cover by facility summary for operators."""

    debtcover_summary_verdict: str
    debtcover_summary_binding: str
    debtcover_summary_overall_bp: int


def debtcover_board(rows: Sequence[DebtcoverRow], *,
                   debtcover_floor_bp: int = 9000) -> DebtcoverBoard:
    """Judge debt service cover by facility row by row against the floor."""
    debtcover_judged = judge_board(
        tuple((row.debtcover_row_name, row.debtcover_row_due_cents,
               row.debtcover_row_paid_cents) for row in rows),
        floor_bp=debtcover_floor_bp,
        verdicts=("debtcover_unpaid", "debtcover_tight", "debtcover_serviced"),
        prefix="debtcover")
    return DebtcoverBoard(
        tuple(DebtcoverLine(*line) for line in debtcover_judged.judged_lines),
        debtcover_judged.judged_binding, debtcover_judged.judged_overall_bp,
        debtcover_judged.judged_total_diff)


def debtcover_summary(board: DebtcoverBoard, *,
                   debtcover_floor_bp: int = 9000) -> DebtcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DebtcoverSummary(
        summary_verdict("debtcover", board.debtcover_overall_bp,
                        debtcover_floor_bp),
        board.debtcover_binding, board.debtcover_overall_bp)
