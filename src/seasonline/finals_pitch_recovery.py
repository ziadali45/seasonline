"""Finals pitch recovery by zone.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("TurfrecoverBoard", "TurfrecoverLine", "TurfrecoverRow", "TurfrecoverSummary",
           "turfrecover_board", "turfrecover_summary")


class TurfrecoverRow(NamedTuple):
    """Declared finals pitch recovery by zone facts for one row."""

    turfrecover_row_name: str
    turfrecover_row_squares: int
    turfrecover_row_recovered: int


class TurfrecoverLine(NamedTuple):
    """Judged finals pitch recovery by zone line for one row."""

    turfrecover_line_name: str
    turfrecover_line_squares: int
    turfrecover_line_recovered: int
    turfrecover_line_rate_bp: int
    turfrecover_line_failed: int
    turfrecover_line_verdict: str


class TurfrecoverBoard(NamedTuple):
    """All finals pitch recovery by zone lines with the binding row named."""

    turfrecover_lines: tuple[TurfrecoverLine, ...]
    turfrecover_binding: str
    turfrecover_overall_bp: int
    turfrecover_total_failed: int


class TurfrecoverSummary(NamedTuple):
    """Headline finals pitch recovery by zone summary for operators."""

    turfrecover_summary_verdict: str
    turfrecover_summary_binding: str
    turfrecover_summary_overall_bp: int


def turfrecover_board(rows: Sequence[TurfrecoverRow], *,
                   turfrecover_floor_bp: int = 9000) -> TurfrecoverBoard:
    """Judge finals pitch recovery by zone row by row against the floor."""
    refuse_empty(rows, "turfrecover_no_rows", "no turfrecover rows declared")
    refuse_range(turfrecover_floor_bp, 0, 10000, "turfrecover_floor_range",
                 "turfrecover floor", " basis points")
    judged: list[TurfrecoverLine] = []
    for row in rows:
        refuse_negative("turfrecover_count_negative",
                        f"turfrecover row {row.turfrecover_row_name!r}",
                        row.turfrecover_row_squares, row.turfrecover_row_recovered)
        turfrecover_rate = basis_points_of(row.turfrecover_row_recovered,
                                        row.turfrecover_row_squares)
        turfrecover_diff = row.turfrecover_row_squares - row.turfrecover_row_recovered
        turfrecover_verdict = ("turfrecover_bare" if not row.turfrecover_row_squares
                            else "turfrecover_patchy" if turfrecover_rate < turfrecover_floor_bp
                            else "turfrecover_ready")
        judged.append(TurfrecoverLine(row.turfrecover_row_name,
                                row.turfrecover_row_squares,
                                row.turfrecover_row_recovered, turfrecover_rate,
                                turfrecover_diff, turfrecover_verdict))
    turfrecover_binding_line = max(
        judged, key=lambda line: line.turfrecover_line_failed)
    turfrecover_overall = basis_points_of(
        sum(row.turfrecover_row_recovered for row in rows),
        sum(row.turfrecover_row_squares for row in rows))
    return TurfrecoverBoard(tuple(judged),
                       turfrecover_binding_line.turfrecover_line_name,
                       turfrecover_overall,
                       sum(line.turfrecover_line_failed for line in judged))


def turfrecover_summary(board: TurfrecoverBoard) -> TurfrecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    turfrecover_headline = ("turfrecover_summary_strong"
                         if board.turfrecover_overall_bp >= 9000
                         else "turfrecover_summary_watch")
    return TurfrecoverSummary(turfrecover_headline, board.turfrecover_binding,
                        board.turfrecover_overall_bp)
