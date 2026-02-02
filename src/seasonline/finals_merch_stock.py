"""Finals merchandise stock cover by line.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MerchcoverBoard", "MerchcoverLine", "MerchcoverRow",
           "MerchcoverSummary", "merchcover_board", "merchcover_summary")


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
    merchcover_judged = judge_board(
        tuple((row.merchcover_row_name, row.merchcover_row_demand_cents,
               row.merchcover_row_stocked_cents) for row in rows),
        floor_bp=merchcover_floor_bp,
        verdicts=("merchcover_empty", "merchcover_short", "merchcover_stocked"),
        prefix="merchcover")
    return MerchcoverBoard(
        tuple(MerchcoverLine(*line) for line in merchcover_judged.judged_lines),
        merchcover_judged.judged_binding, merchcover_judged.judged_overall_bp,
        merchcover_judged.judged_total_diff)


def merchcover_summary(board: MerchcoverBoard, *,
                   merchcover_floor_bp: int = 9000) -> MerchcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MerchcoverSummary(
        summary_verdict("merchcover", board.merchcover_overall_bp,
                        merchcover_floor_bp),
        board.merchcover_binding, board.merchcover_overall_bp)
