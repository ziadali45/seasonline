"""Changing room supervision cover by venue.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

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
    changingcover_judged = judge_board(
        tuple((row.changingcover_row_name, row.changingcover_row_sessions,
               row.changingcover_row_supervised) for row in rows),
        floor_bp=changingcover_floor_bp,
        verdicts=("changingcover_unwatched", "changingcover_gaps", "changingcover_watched"),
        prefix="changingcover", binding_by_rate=True)
    return ChangingcoverBoard(
        tuple(ChangingcoverLine(*line) for line in changingcover_judged.judged_lines),
        changingcover_judged.judged_binding, changingcover_judged.judged_overall_bp,
        changingcover_judged.judged_total_diff)


def changingcover_summary(board: ChangingcoverBoard, *,
                   changingcover_floor_bp: int = 9500) -> ChangingcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ChangingcoverSummary(
        summary_verdict("changingcover", board.changingcover_overall_bp,
                        changingcover_floor_bp),
        board.changingcover_binding, board.changingcover_overall_bp)
