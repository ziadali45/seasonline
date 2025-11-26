"""Finals merchandise stock cover by line.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("MerchcoverBoard", "MerchcoverLine", "MerchcoverRow", "MerchcoverSummary",
           "merchcover_board", "merchcover_summary")


class MerchcoverRow(NamedTuple):
    """Declared finals merchandise stock cover by line facts for one row."""

    merchcover_row_name: str
    merchcover_row_demand_cents: int
    merchcover_row_stocked_cents: int


class MerchcoverLine(NamedTuple):
    """Judged finals merchandise stock cover by line line for one row."""

    merchcover_line_name: str
    merchcover_line_demand_cents: int
    merchcover_line_stocked_cents: int
    merchcover_line_rate_bp: int
    merchcover_line_gap_cents: int
    merchcover_line_verdict: str


class MerchcoverBoard(NamedTuple):
    """All finals merchandise stock cover by line lines with the binding row named."""

    merchcover_lines: tuple[MerchcoverLine, ...]
    merchcover_binding: str
    merchcover_overall_bp: int
    merchcover_total_gap_cents: int


class MerchcoverSummary(NamedTuple):
    """Headline finals merchandise stock cover by line summary for operators."""

    merchcover_summary_verdict: str
    merchcover_summary_binding: str
    merchcover_summary_overall_bp: int


def merchcover_board(rows: Sequence[MerchcoverRow], *,
                   merchcover_floor_bp: int = 9000) -> MerchcoverBoard:
    """Judge finals merchandise stock cover by line row by row against the floor."""
    refuse_empty(rows, "merchcover_no_rows", "no merchcover rows declared")
    refuse_range(merchcover_floor_bp, 0, 10000, "merchcover_floor_range",
                 "merchcover floor", " basis points")
    judged: list[MerchcoverLine] = []
    for row in rows:
        refuse_negative("merchcover_count_negative",
                        f"merchcover row {row.merchcover_row_name!r}",
                        row.merchcover_row_demand_cents, row.merchcover_row_stocked_cents)
        merchcover_rate = basis_points_of(row.merchcover_row_stocked_cents,
                                        row.merchcover_row_demand_cents)
        merchcover_diff = row.merchcover_row_demand_cents - row.merchcover_row_stocked_cents
        merchcover_verdict = ("merchcover_empty" if not row.merchcover_row_demand_cents
                            else "merchcover_short" if merchcover_rate < merchcover_floor_bp
                            else "merchcover_stocked")
        judged.append(MerchcoverLine(row.merchcover_row_name,
                                row.merchcover_row_demand_cents,
                                row.merchcover_row_stocked_cents, merchcover_rate,
                                merchcover_diff, merchcover_verdict))
    merchcover_binding_line = max(
        judged, key=lambda line: line.merchcover_line_gap_cents)
    merchcover_overall = basis_points_of(
        sum(row.merchcover_row_stocked_cents for row in rows),
        sum(row.merchcover_row_demand_cents for row in rows))
    return MerchcoverBoard(tuple(judged),
                       merchcover_binding_line.merchcover_line_name,
                       merchcover_overall,
                       sum(line.merchcover_line_gap_cents for line in judged))


def merchcover_summary(board: MerchcoverBoard) -> MerchcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    merchcover_headline = ("merchcover_summary_strong"
                         if board.merchcover_overall_bp >= 9000
                         else "merchcover_summary_watch")
    return MerchcoverSummary(merchcover_headline, board.merchcover_binding,
                        board.merchcover_overall_bp)
