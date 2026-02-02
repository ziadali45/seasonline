"""Foreign player share by era.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ForeignshareBoard", "ForeignshareLine", "ForeignshareRow",
           "ForeignshareSummary", "foreignshare_board", "foreignshare_summary")


class ForeignshareRow(NamedTuple):
    """Declared foreign player share by era facts for one row."""

    foreignshare_row_name: str
    foreignshare_row_players: int
    foreignshare_row_foreign: int


class ForeignshareLine(NamedTuple):
    """Judged foreign player share by era line for one row."""

    foreignshare_line_name: str
    foreignshare_line_players: int
    foreignshare_line_foreign: int
    foreignshare_line_rate_bp: int
    foreignshare_line_failed: int
    foreignshare_line_verdict: str


class ForeignshareBoard(NamedTuple):
    """All foreign player share by era lines with the binding row named."""

    foreignshare_lines: tuple[ForeignshareLine, ...]
    foreignshare_binding: str
    foreignshare_overall_bp: int
    foreignshare_total_failed: int


class ForeignshareSummary(NamedTuple):
    """Headline foreign player share by era summary for operators."""

    foreignshare_summary_verdict: str
    foreignshare_summary_binding: str
    foreignshare_summary_overall_bp: int


def foreignshare_board(rows: Sequence[ForeignshareRow], *,
                   foreignshare_floor_bp: int = 4000) -> ForeignshareBoard:
    """Judge foreign player share by era row by row against the floor."""
    foreignshare_judged = judge_board(
        tuple((row.foreignshare_row_name, row.foreignshare_row_players,
               row.foreignshare_row_foreign) for row in rows),
        floor_bp=foreignshare_floor_bp,
        verdicts=("foreignshare_absent", "foreignshare_narrow",
                  "foreignshare_open"),
        prefix="foreignshare")
    return ForeignshareBoard(
        tuple(ForeignshareLine(*line) for line in foreignshare_judged.judged_lines),
        foreignshare_judged.judged_binding, foreignshare_judged.judged_overall_bp,
        foreignshare_judged.judged_total_diff)


def foreignshare_summary(board: ForeignshareBoard, *,
                   foreignshare_floor_bp: int = 4000) -> ForeignshareSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ForeignshareSummary(
        summary_verdict("foreignshare", board.foreignshare_overall_bp,
                        foreignshare_floor_bp),
        board.foreignshare_binding, board.foreignshare_overall_bp)
