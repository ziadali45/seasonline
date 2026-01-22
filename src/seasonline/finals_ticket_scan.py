"""Finals ticket scan success by checkpoint.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ScanrateBoard", "ScanrateLine", "ScanrateRow",
           "ScanrateSummary", "scanrate_board", "scanrate_summary")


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
    scanrate_judged = judge_board(
        tuple((row.scanrate_row_name, row.scanrate_row_presented,
               row.scanrate_row_accepted) for row in rows),
        floor_bp=scanrate_floor_bp,
        verdicts=("scanrate_idle", "scanrate_leaking", "scanrate_sealed"),
        prefix="scanrate")
    return ScanrateBoard(tuple(ScanrateLine(*line) for line in scanrate_judged.judged_lines),
                       scanrate_judged.judged_binding, scanrate_judged.judged_overall_bp,
                       scanrate_judged.judged_total_diff)


def scanrate_summary(board: ScanrateBoard, *,
                   scanrate_floor_bp: int = 9500) -> ScanrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ScanrateSummary(
        summary_verdict("scanrate", board.scanrate_overall_bp,
                        scanrate_floor_bp),
        board.scanrate_binding, board.scanrate_overall_bp)
