"""Welfare check completion by squad.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("WelfarecoverBoard", "WelfarecoverLine", "WelfarecoverRow",
           "WelfarecoverSummary", "welfarecover_board", "welfarecover_summary")


class WelfarecoverRow(NamedTuple):
    """Declared welfare check completion by squad facts for one row."""

    welfarecover_row_name: str
    welfarecover_row_players: int
    welfarecover_row_checked: int


class WelfarecoverLine(NamedTuple):
    """Judged welfare check completion by squad line for one row."""

    welfarecover_line_name: str
    welfarecover_line_players: int
    welfarecover_line_checked: int
    welfarecover_line_rate_bp: int
    welfarecover_line_failed: int
    welfarecover_line_verdict: str


class WelfarecoverBoard(NamedTuple):
    """All welfare check completion by squad lines with the binding row named."""

    welfarecover_lines: tuple[WelfarecoverLine, ...]
    welfarecover_binding: str
    welfarecover_overall_bp: int
    welfarecover_total_failed: int


class WelfarecoverSummary(NamedTuple):
    """Headline welfare check completion by squad summary for operators."""

    welfarecover_summary_verdict: str
    welfarecover_summary_binding: str
    welfarecover_summary_overall_bp: int


def welfarecover_board(rows: Sequence[WelfarecoverRow], *,
                   welfarecover_floor_bp: int = 9500) -> WelfarecoverBoard:
    """Judge welfare check completion by squad row by row against the floor."""
    welfarecover_judged = judge_board(
        tuple((row.welfarecover_row_name, row.welfarecover_row_players,
               row.welfarecover_row_checked) for row in rows),
        floor_bp=welfarecover_floor_bp,
        verdicts=("welfarecover_missed", "welfarecover_patchy", "welfarecover_complete"),
        prefix="welfarecover")
    return WelfarecoverBoard(
        tuple(WelfarecoverLine(*line) for line in welfarecover_judged.judged_lines),
        welfarecover_judged.judged_binding, welfarecover_judged.judged_overall_bp,
        welfarecover_judged.judged_total_diff)


def welfarecover_summary(board: WelfarecoverBoard, *,
                   welfarecover_floor_bp: int = 9500) -> WelfarecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return WelfarecoverSummary(
        summary_verdict("welfarecover", board.welfarecover_overall_bp,
                        welfarecover_floor_bp),
        board.welfarecover_binding, board.welfarecover_overall_bp)
