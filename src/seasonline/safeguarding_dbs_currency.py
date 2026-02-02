"""Background check currency by staff group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DbscoverBoard", "DbscoverLine", "DbscoverRow",
           "DbscoverSummary", "dbscover_board", "dbscover_summary")


class DbscoverRow(NamedTuple):
    """Declared background check currency by staff group facts for one row."""

    dbscover_row_name: str
    dbscover_row_staff: int
    dbscover_row_current: int


class DbscoverLine(NamedTuple):
    """Judged background check currency by staff group line for one row."""

    dbscover_line_name: str
    dbscover_line_staff: int
    dbscover_line_current: int
    dbscover_line_rate_bp: int
    dbscover_line_failed: int
    dbscover_line_verdict: str


class DbscoverBoard(NamedTuple):
    """All background check currency by staff group lines with the binding row named."""

    dbscover_lines: tuple[DbscoverLine, ...]
    dbscover_binding: str
    dbscover_overall_bp: int
    dbscover_total_failed: int


class DbscoverSummary(NamedTuple):
    """Headline background check currency by staff group summary for operators."""

    dbscover_summary_verdict: str
    dbscover_summary_binding: str
    dbscover_summary_overall_bp: int


def dbscover_board(rows: Sequence[DbscoverRow], *,
                   dbscover_floor_bp: int = 9800) -> DbscoverBoard:
    """Judge background check currency by staff group row by row against the floor."""
    dbscover_judged = judge_board(
        tuple((row.dbscover_row_name, row.dbscover_row_staff,
               row.dbscover_row_current) for row in rows),
        floor_bp=dbscover_floor_bp,
        verdicts=("dbscover_unchecked", "dbscover_expiring", "dbscover_current"),
        prefix="dbscover")
    return DbscoverBoard(
        tuple(DbscoverLine(*line) for line in dbscover_judged.judged_lines),
        dbscover_judged.judged_binding, dbscover_judged.judged_overall_bp,
        dbscover_judged.judged_total_diff)


def dbscover_summary(board: DbscoverBoard, *,
                   dbscover_floor_bp: int = 9800) -> DbscoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DbscoverSummary(
        summary_verdict("dbscover", board.dbscover_overall_bp,
                        dbscover_floor_bp),
        board.dbscover_binding, board.dbscover_overall_bp)
