"""Welfare check completion by squad.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "welfarecover_no_rows", "no welfarecover rows declared")
    refuse_range(welfarecover_floor_bp, 0, 10000, "welfarecover_floor_range",
                 "welfarecover floor", " basis points")
    judged: list[WelfarecoverLine] = []
    for row in rows:
        refuse_negative("welfarecover_count_negative",
                        f"welfarecover row {row.welfarecover_row_name!r}",
                        row.welfarecover_row_players, row.welfarecover_row_checked)
        welfarecover_rate = basis_points_of(row.welfarecover_row_checked,
                                        row.welfarecover_row_players)
        welfarecover_diff = (row.welfarecover_row_players
                         - row.welfarecover_row_checked)
        welfarecover_verdict = (
            "welfarecover_missed" if not row.welfarecover_row_players
            else "welfarecover_patchy" if welfarecover_rate < welfarecover_floor_bp
            else "welfarecover_complete")
        judged.append(WelfarecoverLine(row.welfarecover_row_name,
                                row.welfarecover_row_players,
                                row.welfarecover_row_checked, welfarecover_rate,
                                welfarecover_diff, welfarecover_verdict))
    welfarecover_binding_line = max(
        judged, key=lambda line: line.welfarecover_line_failed)
    welfarecover_overall = basis_points_of(
        sum(row.welfarecover_row_checked for row in rows),
        sum(row.welfarecover_row_players for row in rows))
    return WelfarecoverBoard(tuple(judged),
                       welfarecover_binding_line.welfarecover_line_name,
                       welfarecover_overall,
                       sum(line.welfarecover_line_failed for line in judged))


def welfarecover_summary(board: WelfarecoverBoard) -> WelfarecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    welfarecover_headline = ("welfarecover_summary_strong"
                         if board.welfarecover_overall_bp >= 9500
                         else "welfarecover_summary_watch")
    return WelfarecoverSummary(welfarecover_headline, board.welfarecover_binding,
                        board.welfarecover_overall_bp)
