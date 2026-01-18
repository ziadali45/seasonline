"""Broadcast power reserve against load.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PowercoverBoard", "PowercoverLine", "PowercoverRow",
           "PowercoverSummary", "powercover_board", "powercover_summary")


class PowercoverRow(NamedTuple):
    """Declared broadcast power reserve against load facts for one row."""

    powercover_row_name: str
    powercover_row_load_cents: int
    powercover_row_reserved_cents: int


class PowercoverLine(NamedTuple):
    """Judged broadcast power reserve against load line for one row."""

    powercover_line_name: str
    powercover_line_load_cents: int
    powercover_line_reserved_cents: int
    powercover_line_rate_bp: int
    powercover_line_gap_cents: int
    powercover_line_verdict: str


class PowercoverBoard(NamedTuple):
    """All broadcast power reserve against load lines with the binding row named."""

    powercover_lines: tuple[PowercoverLine, ...]
    powercover_binding: str
    powercover_overall_bp: int
    powercover_total_gap_cents: int


class PowercoverSummary(NamedTuple):
    """Headline broadcast power reserve against load summary for operators."""

    powercover_summary_verdict: str
    powercover_summary_binding: str
    powercover_summary_overall_bp: int


def powercover_board(rows: Sequence[PowercoverRow], *,
                   powercover_floor_bp: int = 9000) -> PowercoverBoard:
    """Judge broadcast power reserve against load row by row against the floor."""
    powercover_judged = judge_board(
        tuple((row.powercover_row_name, row.powercover_row_load_cents,
               row.powercover_row_reserved_cents) for row in rows),
        floor_bp=powercover_floor_bp,
        verdicts=("powercover_unpowered", "powercover_tight", "powercover_reserved"),
        prefix="powercover")
    return PowercoverBoard(
        tuple(PowercoverLine(*line) for line in powercover_judged.judged_lines),
        powercover_judged.judged_binding, powercover_judged.judged_overall_bp,
        powercover_judged.judged_total_diff)


def powercover_summary(board: PowercoverBoard, *,
                   powercover_floor_bp: int = 9000) -> PowercoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PowercoverSummary(
        summary_verdict("powercover", board.powercover_overall_bp,
                        powercover_floor_bp),
        board.powercover_binding, board.powercover_overall_bp)
