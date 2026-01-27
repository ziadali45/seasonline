"""Historical transfer spend against budget.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SpendcoverBoard", "SpendcoverLine", "SpendcoverRow",
           "SpendcoverSummary", "spendcover_board", "spendcover_summary")


class SpendcoverRow(NamedTuple):
    """Declared historical transfer spend against budget facts for one row."""

    spendcover_row_name: str
    spendcover_row_budget_cents: int
    spendcover_row_spent_cents: int


class SpendcoverLine(NamedTuple):
    """Judged historical transfer spend against budget line for one row."""

    spendcover_line_name: str
    spendcover_line_budget_cents: int
    spendcover_line_spent_cents: int
    spendcover_line_rate_bp: int
    spendcover_line_gap_cents: int
    spendcover_line_verdict: str


class SpendcoverBoard(NamedTuple):
    """All historical transfer spend against budget lines with the binding row named."""

    spendcover_lines: tuple[SpendcoverLine, ...]
    spendcover_binding: str
    spendcover_overall_bp: int
    spendcover_total_gap_cents: int


class SpendcoverSummary(NamedTuple):
    """Headline historical transfer spend against budget summary for operators."""

    spendcover_summary_verdict: str
    spendcover_summary_binding: str
    spendcover_summary_overall_bp: int


def spendcover_board(rows: Sequence[SpendcoverRow], *,
                   spendcover_floor_bp: int = 9000) -> SpendcoverBoard:
    """Judge historical transfer spend against budget row by row against the floor."""
    spendcover_judged = judge_board(
        tuple((row.spendcover_row_name, row.spendcover_row_budget_cents,
               row.spendcover_row_spent_cents) for row in rows),
        floor_bp=spendcover_floor_bp,
        verdicts=("spendcover_unspent", "spendcover_cautious", "spendcover_committed"),
        prefix="spendcover")
    return SpendcoverBoard(
        tuple(SpendcoverLine(*line) for line in spendcover_judged.judged_lines),
        spendcover_judged.judged_binding, spendcover_judged.judged_overall_bp,
        spendcover_judged.judged_total_diff)


def spendcover_summary(board: SpendcoverBoard, *,
                   spendcover_floor_bp: int = 9000) -> SpendcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SpendcoverSummary(
        summary_verdict("spendcover", board.spendcover_overall_bp,
                        spendcover_floor_bp),
        board.spendcover_binding, board.spendcover_overall_bp)
