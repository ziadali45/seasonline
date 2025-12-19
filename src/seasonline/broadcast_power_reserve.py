"""Broadcast power reserve against load.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "powercover_no_rows", "no powercover rows declared")
    refuse_range(powercover_floor_bp, 0, 10000, "powercover_floor_range",
                 "powercover floor", " basis points")
    judged: list[PowercoverLine] = []
    for row in rows:
        refuse_negative("powercover_count_negative",
                        f"powercover row {row.powercover_row_name!r}",
                        row.powercover_row_load_cents, row.powercover_row_reserved_cents)
        powercover_rate = basis_points_of(row.powercover_row_reserved_cents,
                                        row.powercover_row_load_cents)
        powercover_diff = (row.powercover_row_load_cents
                         - row.powercover_row_reserved_cents)
        powercover_verdict = (
            "powercover_unpowered" if not row.powercover_row_load_cents
            else "powercover_tight" if powercover_rate < powercover_floor_bp
            else "powercover_reserved")
        judged.append(PowercoverLine(row.powercover_row_name,
                                row.powercover_row_load_cents,
                                row.powercover_row_reserved_cents, powercover_rate,
                                powercover_diff, powercover_verdict))
    powercover_binding_line = max(
        judged, key=lambda line: line.powercover_line_gap_cents)
    powercover_overall = basis_points_of(
        sum(row.powercover_row_reserved_cents for row in rows),
        sum(row.powercover_row_load_cents for row in rows))
    return PowercoverBoard(tuple(judged),
                       powercover_binding_line.powercover_line_name,
                       powercover_overall,
                       sum(line.powercover_line_gap_cents for line in judged))


def powercover_summary(board: PowercoverBoard) -> PowercoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    powercover_headline = ("powercover_summary_strong"
                         if board.powercover_overall_bp >= 9000
                         else "powercover_summary_watch")
    return PowercoverSummary(powercover_headline, board.powercover_binding,
                        board.powercover_overall_bp)
