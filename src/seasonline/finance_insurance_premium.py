"""Insurance premium cover by policy.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("PremiumcoverBoard", "PremiumcoverLine", "PremiumcoverRow", "PremiumcoverSummary",
           "premiumcover_board", "premiumcover_summary")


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
    refuse_empty(rows, "premiumcover_no_rows", "no premiumcover rows declared")
    refuse_range(premiumcover_floor_bp, 0, 10000, "premiumcover_floor_range",
                 "premiumcover floor", " basis points")
    judged: list[PremiumcoverLine] = []
    for row in rows:
        refuse_negative("premiumcover_count_negative",
                        f"premiumcover row {row.premiumcover_row_name!r}",
                        row.premiumcover_row_premium_cents, row.premiumcover_row_funded_cents)
        premiumcover_rate = basis_points_of(row.premiumcover_row_funded_cents,
                                        row.premiumcover_row_premium_cents)
        premiumcover_diff = (row.premiumcover_row_premium_cents
                         - row.premiumcover_row_funded_cents)
        premiumcover_verdict = (
            "premiumcover_uninsured" if not row.premiumcover_row_premium_cents
            else "premiumcover_partial" if premiumcover_rate < premiumcover_floor_bp
            else "premiumcover_covered")
        judged.append(PremiumcoverLine(row.premiumcover_row_name,
                                row.premiumcover_row_premium_cents,
                                row.premiumcover_row_funded_cents, premiumcover_rate,
                                premiumcover_diff, premiumcover_verdict))
    premiumcover_binding_line = max(
        judged, key=lambda line: line.premiumcover_line_gap_cents)
    premiumcover_overall = basis_points_of(
        sum(row.premiumcover_row_funded_cents for row in rows),
        sum(row.premiumcover_row_premium_cents for row in rows))
    return PremiumcoverBoard(tuple(judged),
                       premiumcover_binding_line.premiumcover_line_name,
                       premiumcover_overall,
                       sum(line.premiumcover_line_gap_cents for line in judged))


def premiumcover_summary(board: PremiumcoverBoard) -> PremiumcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    premiumcover_headline = ("premiumcover_summary_strong"
                         if board.premiumcover_overall_bp >= 9500
                         else "premiumcover_summary_watch")
    return PremiumcoverSummary(premiumcover_headline, board.premiumcover_binding,
                        board.premiumcover_overall_bp)
