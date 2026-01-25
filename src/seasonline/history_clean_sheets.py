"""Clean sheet rate by defensive era.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SheetrateBoard", "SheetrateLine", "SheetrateRow",
           "SheetrateSummary", "sheetrate_board", "sheetrate_summary")


class SheetrateRow(NamedTuple):
    """Declared clean sheet rate by defensive era facts for one row."""

    sheetrate_row_name: str
    sheetrate_row_matches: int
    sheetrate_row_clean_sheets: int


class SheetrateLine(NamedTuple):
    """Judged clean sheet rate by defensive era line for one row."""

    sheetrate_line_name: str
    sheetrate_line_matches: int
    sheetrate_line_clean_sheets: int
    sheetrate_line_rate_bp: int
    sheetrate_line_failed: int
    sheetrate_line_verdict: str


class SheetrateBoard(NamedTuple):
    """All clean sheet rate by defensive era lines with the binding row named."""

    sheetrate_lines: tuple[SheetrateLine, ...]
    sheetrate_binding: str
    sheetrate_overall_bp: int
    sheetrate_total_failed: int


class SheetrateSummary(NamedTuple):
    """Headline clean sheet rate by defensive era summary for operators."""

    sheetrate_summary_verdict: str
    sheetrate_summary_binding: str
    sheetrate_summary_overall_bp: int


def sheetrate_board(rows: Sequence[SheetrateRow], *,
                   sheetrate_floor_bp: int = 3000) -> SheetrateBoard:
    """Judge clean sheet rate by defensive era row by row against the floor."""
    sheetrate_judged = judge_board(
        tuple((row.sheetrate_row_name, row.sheetrate_row_matches,
               row.sheetrate_row_clean_sheets) for row in rows),
        floor_bp=sheetrate_floor_bp,
        verdicts=("sheetrate_leaking", "sheetrate_open", "sheetrate_solid"),
        prefix="sheetrate")
    return SheetrateBoard(
        tuple(SheetrateLine(*line) for line in sheetrate_judged.judged_lines),
        sheetrate_judged.judged_binding, sheetrate_judged.judged_overall_bp,
        sheetrate_judged.judged_total_diff)


def sheetrate_summary(board: SheetrateBoard, *,
                   sheetrate_floor_bp: int = 3000) -> SheetrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SheetrateSummary(
        summary_verdict("sheetrate", board.sheetrate_overall_bp,
                        sheetrate_floor_bp),
        board.sheetrate_binding, board.sheetrate_overall_bp)
