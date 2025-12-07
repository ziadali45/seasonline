"""Sponsor yield against contracted value.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SponsoryieldBoard", "SponsoryieldLine", "SponsoryieldRow", "SponsoryieldSummary",
           "sponsoryield_board", "sponsoryield_summary")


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
    refuse_empty(rows, "sponsoryield_no_rows", "no sponsoryield rows declared")
    refuse_range(sponsoryield_floor_bp, 0, 10000, "sponsoryield_floor_range",
                 "sponsoryield floor", " basis points")
    judged: list[SponsoryieldLine] = []
    for row in rows:
        refuse_negative("sponsoryield_count_negative",
                        f"sponsoryield row {row.sponsoryield_row_name!r}",
                        row.sponsoryield_row_contracted_cents, row.sponsoryield_row_delivered_cents)
        sponsoryield_rate = basis_points_of(row.sponsoryield_row_delivered_cents,
                                        row.sponsoryield_row_contracted_cents)
        sponsoryield_diff = (row.sponsoryield_row_contracted_cents
                         - row.sponsoryield_row_delivered_cents)
        sponsoryield_verdict = (
            "sponsoryield_dormant" if not row.sponsoryield_row_contracted_cents
            else "sponsoryield_soft" if sponsoryield_rate < sponsoryield_floor_bp
            else "sponsoryield_delivering")
        judged.append(SponsoryieldLine(row.sponsoryield_row_name,
                                row.sponsoryield_row_contracted_cents,
                                row.sponsoryield_row_delivered_cents, sponsoryield_rate,
                                sponsoryield_diff, sponsoryield_verdict))
    sponsoryield_binding_line = max(
        judged, key=lambda line: line.sponsoryield_line_gap_cents)
    sponsoryield_overall = basis_points_of(
        sum(row.sponsoryield_row_delivered_cents for row in rows),
        sum(row.sponsoryield_row_contracted_cents for row in rows))
    return SponsoryieldBoard(tuple(judged),
                       sponsoryield_binding_line.sponsoryield_line_name,
                       sponsoryield_overall,
                       sum(line.sponsoryield_line_gap_cents for line in judged))


def sponsoryield_summary(board: SponsoryieldBoard) -> SponsoryieldSummary:
    """Headline verdict: overall rate against the declared floor."""
    sponsoryield_headline = ("sponsoryield_summary_strong"
                         if board.sponsoryield_overall_bp >= 8500
                         else "sponsoryield_summary_watch")
    return SponsoryieldSummary(sponsoryield_headline, board.sponsoryield_binding,
                        board.sponsoryield_overall_bp)
