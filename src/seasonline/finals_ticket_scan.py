"""Finals ticket scan success by checkpoint.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("ScanrateBoard", "ScanrateLine", "ScanrateRow", "ScanrateSummary",
           "scanrate_board", "scanrate_summary")


class ScanrateRow(NamedTuple):
    """Declared finals ticket scan success by checkpoint facts for one row."""

    scanrate_row_name: str
    scanrate_row_presented: int
    scanrate_row_accepted: int


class ScanrateLine(NamedTuple):
    """Judged finals ticket scan success by checkpoint line for one row."""

    scanrate_line_name: str
    scanrate_line_presented: int
    scanrate_line_accepted: int
    scanrate_line_rate_bp: int
    scanrate_line_failed: int
    scanrate_line_verdict: str


class ScanrateBoard(NamedTuple):
    """All finals ticket scan success by checkpoint lines with the binding row named."""

    scanrate_lines: tuple[ScanrateLine, ...]
    scanrate_binding: str
    scanrate_overall_bp: int
    scanrate_total_failed: int


class ScanrateSummary(NamedTuple):
    """Headline finals ticket scan success by checkpoint summary for operators."""

    scanrate_summary_verdict: str
    scanrate_summary_binding: str
    scanrate_summary_overall_bp: int


def scanrate_board(rows: Sequence[ScanrateRow], *,
                   scanrate_floor_bp: int = 9500) -> ScanrateBoard:
    """Judge finals ticket scan success by checkpoint row by row against the floor."""
    refuse_empty(rows, "scanrate_no_rows", "no scanrate rows declared")
    refuse_range(scanrate_floor_bp, 0, 10000, "scanrate_floor_range",
                 "scanrate floor", " basis points")
    judged: list[ScanrateLine] = []
    for row in rows:
        refuse_negative("scanrate_count_negative",
                        f"scanrate row {row.scanrate_row_name!r}",
                        row.scanrate_row_presented, row.scanrate_row_accepted)
        scanrate_rate = basis_points_of(row.scanrate_row_accepted,
                                        row.scanrate_row_presented)
        scanrate_diff = row.scanrate_row_presented - row.scanrate_row_accepted
        scanrate_verdict = ("scanrate_idle" if not row.scanrate_row_presented
                            else "scanrate_leaking" if scanrate_rate < scanrate_floor_bp
                            else "scanrate_sealed")
        judged.append(ScanrateLine(row.scanrate_row_name,
                                row.scanrate_row_presented,
                                row.scanrate_row_accepted, scanrate_rate,
                                scanrate_diff, scanrate_verdict))
    scanrate_binding_line = max(
        judged, key=lambda line: line.scanrate_line_failed)
    scanrate_overall = basis_points_of(
        sum(row.scanrate_row_accepted for row in rows),
        sum(row.scanrate_row_presented for row in rows))
    return ScanrateBoard(tuple(judged),
                       scanrate_binding_line.scanrate_line_name,
                       scanrate_overall,
                       sum(line.scanrate_line_failed for line in judged))


def scanrate_summary(board: ScanrateBoard) -> ScanrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    scanrate_headline = ("scanrate_summary_strong"
                         if board.scanrate_overall_bp >= 9500
                         else "scanrate_summary_watch")
    return ScanrateSummary(scanrate_headline, board.scanrate_binding,
                        board.scanrate_overall_bp)
