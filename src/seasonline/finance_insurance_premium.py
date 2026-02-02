"""Insurance premium cover by policy.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PremiumcoverBoard", "PremiumcoverLine", "PremiumcoverRow",
           "PremiumcoverSummary", "premiumcover_board", "premiumcover_summary")


class PremiumcoverRow(NamedTuple):
    """Declared insurance premium cover by policy facts for one row."""

    premiumcover_row_name: str
    premiumcover_row_premium_cents: int
    premiumcover_row_funded_cents: int


class PremiumcoverLine(NamedTuple):
    """Judged insurance premium cover by policy line for one row."""

    premiumcover_line_name: str
    premiumcover_line_premium_cents: int
    premiumcover_line_funded_cents: int
    premiumcover_line_rate_bp: int
    premiumcover_line_gap_cents: int
    premiumcover_line_verdict: str


class PremiumcoverBoard(NamedTuple):
    """All insurance premium cover by policy lines with the binding row named."""

    premiumcover_lines: tuple[PremiumcoverLine, ...]
    premiumcover_binding: str
    premiumcover_overall_bp: int
    premiumcover_total_gap_cents: int


class PremiumcoverSummary(NamedTuple):
    """Headline insurance premium cover by policy summary for operators."""

    premiumcover_summary_verdict: str
    premiumcover_summary_binding: str
    premiumcover_summary_overall_bp: int


def premiumcover_board(rows: Sequence[PremiumcoverRow], *,
                   premiumcover_floor_bp: int = 9500) -> PremiumcoverBoard:
    """Judge insurance premium cover by policy row by row against the floor."""
    premiumcover_judged = judge_board(
        tuple((row.premiumcover_row_name, row.premiumcover_row_premium_cents,
               row.premiumcover_row_funded_cents) for row in rows),
        floor_bp=premiumcover_floor_bp,
        verdicts=("premiumcover_uninsured", "premiumcover_partial", "premiumcover_covered"),
        prefix="premiumcover")
    return PremiumcoverBoard(
        tuple(PremiumcoverLine(*line) for line in premiumcover_judged.judged_lines),
        premiumcover_judged.judged_binding, premiumcover_judged.judged_overall_bp,
        premiumcover_judged.judged_total_diff)


def premiumcover_summary(board: PremiumcoverBoard, *,
                   premiumcover_floor_bp: int = 9500) -> PremiumcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PremiumcoverSummary(
        summary_verdict("premiumcover", board.premiumcover_overall_bp,
                        premiumcover_floor_bp),
        board.premiumcover_binding, board.premiumcover_overall_bp)
