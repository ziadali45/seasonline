"""Changing room supervision cover by venue.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("ChangingcoverBoard", "ChangingcoverLine", "ChangingcoverRow",
           "ChangingcoverSummary", "changingcover_board", "changingcover_summary")


class ChangingcoverRow(NamedTuple):
    """Declared changing room supervision cover by venue facts for one row."""

    changingcover_row_name: str
    changingcover_row_sessions: int
    changingcover_row_supervised: int


class ChangingcoverLine(NamedTuple):
    """Judged changing room supervision cover by venue line for one row."""

    changingcover_line_name: str
    changingcover_line_sessions: int
    changingcover_line_supervised: int
    changingcover_line_rate_bp: int
    changingcover_line_spare: int
    changingcover_line_verdict: str


class ChangingcoverBoard(NamedTuple):
    """All changing room supervision cover by venue lines with the binding row named."""

    changingcover_lines: tuple[ChangingcoverLine, ...]
    changingcover_binding: str
    changingcover_overall_bp: int
    changingcover_total_spare: int


class ChangingcoverSummary(NamedTuple):
    """Headline changing room supervision cover by venue summary for operators."""

    changingcover_summary_verdict: str
    changingcover_summary_binding: str
    changingcover_summary_overall_bp: int


def changingcover_board(rows: Sequence[ChangingcoverRow], *,
                   changingcover_floor_bp: int = 9500) -> ChangingcoverBoard:
    """Judge changing room supervision cover by venue row by row against the floor."""
    refuse_empty(rows, "changingcover_no_rows", "no changingcover rows declared")
    refuse_range(changingcover_floor_bp, 0, 10000, "changingcover_floor_range",
                 "changingcover floor", " basis points")
    judged: list[ChangingcoverLine] = []
    for row in rows:
        refuse_negative("changingcover_count_negative",
                        f"changingcover row {row.changingcover_row_name!r}",
                        row.changingcover_row_sessions, row.changingcover_row_supervised)
        changingcover_rate = basis_points_of(row.changingcover_row_supervised,
                                        row.changingcover_row_sessions)
        changingcover_diff = (row.changingcover_row_sessions
                         - row.changingcover_row_supervised)
        changingcover_verdict = (
            "changingcover_unwatched" if not row.changingcover_row_sessions
            else "changingcover_gaps" if changingcover_rate < changingcover_floor_bp
            else "changingcover_watched")
        judged.append(ChangingcoverLine(row.changingcover_row_name,
                                row.changingcover_row_sessions,
                                row.changingcover_row_supervised, changingcover_rate,
                                changingcover_diff, changingcover_verdict))
    changingcover_binding_line = max(
        judged, key=lambda line: line.changingcover_line_rate_bp)
    changingcover_overall = basis_points_of(
        sum(row.changingcover_row_supervised for row in rows),
        sum(row.changingcover_row_sessions for row in rows))
    return ChangingcoverBoard(tuple(judged),
                       changingcover_binding_line.changingcover_line_name,
                       changingcover_overall,
                       sum(line.changingcover_line_spare for line in judged))


def changingcover_summary(board: ChangingcoverBoard) -> ChangingcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    changingcover_headline = ("changingcover_summary_strong"
                         if board.changingcover_overall_bp >= 9500
                         else "changingcover_summary_watch")
    return ChangingcoverSummary(changingcover_headline, board.changingcover_binding,
                        board.changingcover_overall_bp)
