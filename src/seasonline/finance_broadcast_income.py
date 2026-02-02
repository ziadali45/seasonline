"""Broadcast income against forecast.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("BroadcastyieldBoard", "BroadcastyieldLine", "BroadcastyieldRow",
           "BroadcastyieldSummary", "broadcastyield_board", "broadcastyield_summary")


class BroadcastyieldRow(NamedTuple):
    """Declared broadcast income against forecast facts for one row."""

    broadcastyield_row_name: str
    broadcastyield_row_forecast_cents: int
    broadcastyield_row_received_cents: int


class BroadcastyieldLine(NamedTuple):
    """Judged broadcast income against forecast line for one row."""

    broadcastyield_line_name: str
    broadcastyield_line_forecast_cents: int
    broadcastyield_line_received_cents: int
    broadcastyield_line_rate_bp: int
    broadcastyield_line_gap_cents: int
    broadcastyield_line_verdict: str


class BroadcastyieldBoard(NamedTuple):
    """All broadcast income against forecast lines with the binding row named."""

    broadcastyield_lines: tuple[BroadcastyieldLine, ...]
    broadcastyield_binding: str
    broadcastyield_overall_bp: int
    broadcastyield_total_gap_cents: int


class BroadcastyieldSummary(NamedTuple):
    """Headline broadcast income against forecast summary for operators."""

    broadcastyield_summary_verdict: str
    broadcastyield_summary_binding: str
    broadcastyield_summary_overall_bp: int


def broadcastyield_board(rows: Sequence[BroadcastyieldRow], *,
                   broadcastyield_floor_bp: int = 9000) -> BroadcastyieldBoard:
    """Judge broadcast income against forecast row by row against the floor."""
    broadcastyield_judged = judge_board(
        tuple((row.broadcastyield_row_name, row.broadcastyield_row_forecast_cents,
               row.broadcastyield_row_received_cents) for row in rows),
        floor_bp=broadcastyield_floor_bp,
        verdicts=("broadcastyield_unpaid", "broadcastyield_soft", "broadcastyield_delivering"),
        prefix="broadcastyield")
    return BroadcastyieldBoard(
        tuple(BroadcastyieldLine(*line) for line in broadcastyield_judged.judged_lines),
        broadcastyield_judged.judged_binding, broadcastyield_judged.judged_overall_bp,
        broadcastyield_judged.judged_total_diff)


def broadcastyield_summary(board: BroadcastyieldBoard, *,
                   broadcastyield_floor_bp: int = 9000) -> BroadcastyieldSummary:
    """Headline verdict: overall rate against the declared floor."""
    return BroadcastyieldSummary(
        summary_verdict("broadcastyield", board.broadcastyield_overall_bp,
                        broadcastyield_floor_bp),
        board.broadcastyield_binding, board.broadcastyield_overall_bp)
