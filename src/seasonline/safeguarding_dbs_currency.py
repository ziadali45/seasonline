"""Background check currency by staff group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "dbscover_no_rows", "no dbscover rows declared")
    refuse_range(dbscover_floor_bp, 0, 10000, "dbscover_floor_range",
                 "dbscover floor", " basis points")
    judged: list[DbscoverLine] = []
    for row in rows:
        refuse_negative("dbscover_count_negative",
                        f"dbscover row {row.dbscover_row_name!r}",
                        row.dbscover_row_staff, row.dbscover_row_current)
        dbscover_rate = basis_points_of(row.dbscover_row_current,
                                        row.dbscover_row_staff)
        dbscover_diff = (row.dbscover_row_staff
                         - row.dbscover_row_current)
        dbscover_verdict = (
            "dbscover_unchecked" if not row.dbscover_row_staff
            else "dbscover_expiring" if dbscover_rate < dbscover_floor_bp
            else "dbscover_current")
        judged.append(DbscoverLine(row.dbscover_row_name,
                                row.dbscover_row_staff,
                                row.dbscover_row_current, dbscover_rate,
                                dbscover_diff, dbscover_verdict))
    dbscover_binding_line = max(
        judged, key=lambda line: line.dbscover_line_failed)
    dbscover_overall = basis_points_of(
        sum(row.dbscover_row_current for row in rows),
        sum(row.dbscover_row_staff for row in rows))
    return DbscoverBoard(tuple(judged),
                       dbscover_binding_line.dbscover_line_name,
                       dbscover_overall,
                       sum(line.dbscover_line_failed for line in judged))


def dbscover_summary(board: DbscoverBoard) -> DbscoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    dbscover_headline = ("dbscover_summary_strong"
                         if board.dbscover_overall_bp >= 9800
                         else "dbscover_summary_watch")
    return DbscoverSummary(dbscover_headline, board.dbscover_binding,
                        board.dbscover_overall_bp)
