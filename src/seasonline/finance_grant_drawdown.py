"""Grant drawdown against award by programme.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("GrantdrawBoard", "GrantdrawLine", "GrantdrawRow", "GrantdrawSummary",
           "grantdraw_board", "grantdraw_summary")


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
    refuse_empty(rows, "grantdraw_no_rows", "no grantdraw rows declared")
    refuse_range(grantdraw_floor_bp, 0, 10000, "grantdraw_floor_range",
                 "grantdraw floor", " basis points")
    judged: list[GrantdrawLine] = []
    for row in rows:
        refuse_negative("grantdraw_count_negative",
                        f"grantdraw row {row.grantdraw_row_name!r}",
                        row.grantdraw_row_awarded_cents, row.grantdraw_row_drawn_cents)
        grantdraw_rate = basis_points_of(row.grantdraw_row_drawn_cents,
                                        row.grantdraw_row_awarded_cents)
        grantdraw_diff = (row.grantdraw_row_awarded_cents
                         - row.grantdraw_row_drawn_cents)
        grantdraw_verdict = (
            "grantdraw_undrawn" if not row.grantdraw_row_awarded_cents
            else "grantdraw_slow" if grantdraw_rate < grantdraw_floor_bp
            else "grantdraw_flowing")
        judged.append(GrantdrawLine(row.grantdraw_row_name,
                                row.grantdraw_row_awarded_cents,
                                row.grantdraw_row_drawn_cents, grantdraw_rate,
                                grantdraw_diff, grantdraw_verdict))
    grantdraw_binding_line = max(
        judged, key=lambda line: line.grantdraw_line_gap_cents)
    grantdraw_overall = basis_points_of(
        sum(row.grantdraw_row_drawn_cents for row in rows),
        sum(row.grantdraw_row_awarded_cents for row in rows))
    return GrantdrawBoard(tuple(judged),
                       grantdraw_binding_line.grantdraw_line_name,
                       grantdraw_overall,
                       sum(line.grantdraw_line_gap_cents for line in judged))


def grantdraw_summary(board: GrantdrawBoard) -> GrantdrawSummary:
    """Headline verdict: overall rate against the declared floor."""
    grantdraw_headline = ("grantdraw_summary_strong"
                         if board.grantdraw_overall_bp >= 8000
                         else "grantdraw_summary_watch")
    return GrantdrawSummary(grantdraw_headline, board.grantdraw_binding,
                        board.grantdraw_overall_bp)
