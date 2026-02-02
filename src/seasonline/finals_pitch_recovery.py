"""Finals pitch recovery by zone.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TurfrecoverBoard", "TurfrecoverLine", "TurfrecoverRow",
           "TurfrecoverSummary", "turfrecover_board", "turfrecover_summary")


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
    turfrecover_judged = judge_board(
        tuple((row.turfrecover_row_name, row.turfrecover_row_squares,
               row.turfrecover_row_recovered) for row in rows),
        floor_bp=turfrecover_floor_bp,
        verdicts=("turfrecover_bare", "turfrecover_patchy", "turfrecover_ready"),
        prefix="turfrecover")
    return TurfrecoverBoard(
        tuple(TurfrecoverLine(*line) for line in turfrecover_judged.judged_lines),
        turfrecover_judged.judged_binding, turfrecover_judged.judged_overall_bp,
        turfrecover_judged.judged_total_diff)


def turfrecover_summary(board: TurfrecoverBoard, *,
                   turfrecover_floor_bp: int = 9000) -> TurfrecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TurfrecoverSummary(
        summary_verdict("turfrecover", board.turfrecover_overall_bp,
                        turfrecover_floor_bp),
        board.turfrecover_binding, board.turfrecover_overall_bp)
