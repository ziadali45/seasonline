"""Sponsor yield against contracted value.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SponsoryieldBoard", "SponsoryieldLine", "SponsoryieldRow",
           "SponsoryieldSummary", "sponsoryield_board", "sponsoryield_summary")


class SponsoryieldRow(NamedTuple):
    """Declared sponsor yield against contracted value facts for one row."""

    sponsoryield_row_name: str
    sponsoryield_row_contracted_cents: int
    sponsoryield_row_delivered_cents: int


class SponsoryieldLine(NamedTuple):
    """Judged sponsor yield against contracted value line for one row."""

    sponsoryield_line_name: str
    sponsoryield_line_contracted_cents: int
    sponsoryield_line_delivered_cents: int
    sponsoryield_line_rate_bp: int
    sponsoryield_line_gap_cents: int
    sponsoryield_line_verdict: str


class SponsoryieldBoard(NamedTuple):
    """All sponsor yield against contracted value lines with the binding row named."""

    sponsoryield_lines: tuple[SponsoryieldLine, ...]
    sponsoryield_binding: str
    sponsoryield_overall_bp: int
    sponsoryield_total_gap_cents: int


class SponsoryieldSummary(NamedTuple):
    """Headline sponsor yield against contracted value summary for operators."""

    sponsoryield_summary_verdict: str
    sponsoryield_summary_binding: str
    sponsoryield_summary_overall_bp: int


def sponsoryield_board(rows: Sequence[SponsoryieldRow], *,
                   sponsoryield_floor_bp: int = 8500) -> SponsoryieldBoard:
    """Judge sponsor yield against contracted value row by row against the floor."""
    sponsoryield_judged = judge_board(
        tuple((row.sponsoryield_row_name, row.sponsoryield_row_contracted_cents,
               row.sponsoryield_row_delivered_cents) for row in rows),
        floor_bp=sponsoryield_floor_bp,
        verdicts=("sponsoryield_dormant", "sponsoryield_soft", "sponsoryield_delivering"),
        prefix="sponsoryield")
    return SponsoryieldBoard(
        tuple(SponsoryieldLine(*line) for line in sponsoryield_judged.judged_lines),
        sponsoryield_judged.judged_binding, sponsoryield_judged.judged_overall_bp,
        sponsoryield_judged.judged_total_diff)


def sponsoryield_summary(board: SponsoryieldBoard, *,
                   sponsoryield_floor_bp: int = 8500) -> SponsoryieldSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SponsoryieldSummary(
        summary_verdict("sponsoryield", board.sponsoryield_overall_bp,
                        sponsoryield_floor_bp),
        board.sponsoryield_binding, board.sponsoryield_overall_bp)
