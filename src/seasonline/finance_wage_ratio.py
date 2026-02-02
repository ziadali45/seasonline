"""Club wage bill against revenue by stream.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("WageratioBoard", "WageratioLine", "WageratioRow",
           "WageratioSummary", "wageratio_board", "wageratio_summary")


class WageratioRow(NamedTuple):
    """Declared club wage bill against revenue by stream facts for one row."""

    wageratio_row_name: str
    wageratio_row_revenue_cents: int
    wageratio_row_wages_cents: int


class WageratioLine(NamedTuple):
    """Judged club wage bill against revenue by stream line for one row."""

    wageratio_line_name: str
    wageratio_line_revenue_cents: int
    wageratio_line_wages_cents: int
    wageratio_line_rate_bp: int
    wageratio_line_gap_cents: int
    wageratio_line_verdict: str


class WageratioBoard(NamedTuple):
    """All club wage bill against revenue by stream lines with the binding row named."""

    wageratio_lines: tuple[WageratioLine, ...]
    wageratio_binding: str
    wageratio_overall_bp: int
    wageratio_total_gap_cents: int


class WageratioSummary(NamedTuple):
    """Headline club wage bill against revenue by stream summary for operators."""

    wageratio_summary_verdict: str
    wageratio_summary_binding: str
    wageratio_summary_overall_bp: int


def wageratio_board(rows: Sequence[WageratioRow], *,
                   wageratio_floor_bp: int = 7000) -> WageratioBoard:
    """Judge club wage bill against revenue by stream row by row against the floor."""
    wageratio_judged = judge_board(
        tuple((row.wageratio_row_name, row.wageratio_row_revenue_cents,
               row.wageratio_row_wages_cents) for row in rows),
        floor_bp=wageratio_floor_bp,
        verdicts=("wageratio_unfunded", "wageratio_stretched", "wageratio_balanced"),
        prefix="wageratio")
    return WageratioBoard(
        tuple(WageratioLine(*line) for line in wageratio_judged.judged_lines),
        wageratio_judged.judged_binding, wageratio_judged.judged_overall_bp,
        wageratio_judged.judged_total_diff)


def wageratio_summary(board: WageratioBoard, *,
                   wageratio_floor_bp: int = 7000) -> WageratioSummary:
    """Headline verdict: overall rate against the declared floor."""
    return WageratioSummary(
        summary_verdict("wageratio", board.wageratio_overall_bp,
                        wageratio_floor_bp),
        board.wageratio_binding, board.wageratio_overall_bp)
