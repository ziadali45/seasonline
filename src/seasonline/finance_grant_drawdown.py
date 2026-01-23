"""Grant drawdown against award by programme.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GrantdrawBoard", "GrantdrawLine", "GrantdrawRow",
           "GrantdrawSummary", "grantdraw_board", "grantdraw_summary")


class GrantdrawRow(NamedTuple):
    """Declared grant drawdown against award by programme facts for one row."""

    grantdraw_row_name: str
    grantdraw_row_awarded_cents: int
    grantdraw_row_drawn_cents: int


class GrantdrawLine(NamedTuple):
    """Judged grant drawdown against award by programme line for one row."""

    grantdraw_line_name: str
    grantdraw_line_awarded_cents: int
    grantdraw_line_drawn_cents: int
    grantdraw_line_rate_bp: int
    grantdraw_line_gap_cents: int
    grantdraw_line_verdict: str


class GrantdrawBoard(NamedTuple):
    """All grant drawdown against award by programme lines with the binding row named."""

    grantdraw_lines: tuple[GrantdrawLine, ...]
    grantdraw_binding: str
    grantdraw_overall_bp: int
    grantdraw_total_gap_cents: int


class GrantdrawSummary(NamedTuple):
    """Headline grant drawdown against award by programme summary for operators."""

    grantdraw_summary_verdict: str
    grantdraw_summary_binding: str
    grantdraw_summary_overall_bp: int


def grantdraw_board(rows: Sequence[GrantdrawRow], *,
                   grantdraw_floor_bp: int = 8000) -> GrantdrawBoard:
    """Judge grant drawdown against award by programme row by row against the floor."""
    grantdraw_judged = judge_board(
        tuple((row.grantdraw_row_name, row.grantdraw_row_awarded_cents,
               row.grantdraw_row_drawn_cents) for row in rows),
        floor_bp=grantdraw_floor_bp,
        verdicts=("grantdraw_undrawn", "grantdraw_slow", "grantdraw_flowing"),
        prefix="grantdraw")
    return GrantdrawBoard(
        tuple(GrantdrawLine(*line) for line in grantdraw_judged.judged_lines),
        grantdraw_judged.judged_binding, grantdraw_judged.judged_overall_bp,
        grantdraw_judged.judged_total_diff)


def grantdraw_summary(board: GrantdrawBoard, *,
                   grantdraw_floor_bp: int = 8000) -> GrantdrawSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GrantdrawSummary(
        summary_verdict("grantdraw", board.grantdraw_overall_bp,
                        grantdraw_floor_bp),
        board.grantdraw_binding, board.grantdraw_overall_bp)
