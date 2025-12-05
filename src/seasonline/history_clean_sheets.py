"""Clean sheet rate by defensive era.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SheetrateBoard", "SheetrateLine", "SheetrateRow", "SheetrateSummary",
           "sheetrate_board", "sheetrate_summary")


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
    refuse_empty(rows, "sheetrate_no_rows", "no sheetrate rows declared")
    refuse_range(sheetrate_floor_bp, 0, 10000, "sheetrate_floor_range",
                 "sheetrate floor", " basis points")
    judged: list[SheetrateLine] = []
    for row in rows:
        refuse_negative("sheetrate_count_negative",
                        f"sheetrate row {row.sheetrate_row_name!r}",
                        row.sheetrate_row_matches, row.sheetrate_row_clean_sheets)
        sheetrate_rate = basis_points_of(row.sheetrate_row_clean_sheets,
                                        row.sheetrate_row_matches)
        sheetrate_diff = (row.sheetrate_row_matches
                         - row.sheetrate_row_clean_sheets)
        sheetrate_verdict = (
            "sheetrate_leaking" if not row.sheetrate_row_matches
            else "sheetrate_open" if sheetrate_rate < sheetrate_floor_bp
            else "sheetrate_solid")
        judged.append(SheetrateLine(row.sheetrate_row_name,
                                row.sheetrate_row_matches,
                                row.sheetrate_row_clean_sheets, sheetrate_rate,
                                sheetrate_diff, sheetrate_verdict))
    sheetrate_binding_line = max(
        judged, key=lambda line: line.sheetrate_line_failed)
    sheetrate_overall = basis_points_of(
        sum(row.sheetrate_row_clean_sheets for row in rows),
        sum(row.sheetrate_row_matches for row in rows))
    return SheetrateBoard(tuple(judged),
                       sheetrate_binding_line.sheetrate_line_name,
                       sheetrate_overall,
                       sum(line.sheetrate_line_failed for line in judged))


def sheetrate_summary(board: SheetrateBoard) -> SheetrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    sheetrate_headline = ("sheetrate_summary_strong"
                         if board.sheetrate_overall_bp >= 3000
                         else "sheetrate_summary_watch")
    return SheetrateSummary(sheetrate_headline, board.sheetrate_binding,
                        board.sheetrate_overall_bp)
