"""Club wage bill against revenue by stream.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("WageratioBoard", "WageratioLine", "WageratioRow", "WageratioSummary",
           "wageratio_board", "wageratio_summary")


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
    refuse_empty(rows, "wageratio_no_rows", "no wageratio rows declared")
    refuse_range(wageratio_floor_bp, 0, 10000, "wageratio_floor_range",
                 "wageratio floor", " basis points")
    judged: list[WageratioLine] = []
    for row in rows:
        refuse_negative("wageratio_count_negative",
                        f"wageratio row {row.wageratio_row_name!r}",
                        row.wageratio_row_revenue_cents, row.wageratio_row_wages_cents)
        wageratio_rate = basis_points_of(row.wageratio_row_wages_cents,
                                        row.wageratio_row_revenue_cents)
        wageratio_diff = (row.wageratio_row_revenue_cents
                         - row.wageratio_row_wages_cents)
        wageratio_verdict = (
            "wageratio_unfunded" if not row.wageratio_row_revenue_cents
            else "wageratio_stretched" if wageratio_rate < wageratio_floor_bp
            else "wageratio_balanced")
        judged.append(WageratioLine(row.wageratio_row_name,
                                row.wageratio_row_revenue_cents,
                                row.wageratio_row_wages_cents, wageratio_rate,
                                wageratio_diff, wageratio_verdict))
    wageratio_binding_line = max(
        judged, key=lambda line: line.wageratio_line_gap_cents)
    wageratio_overall = basis_points_of(
        sum(row.wageratio_row_wages_cents for row in rows),
        sum(row.wageratio_row_revenue_cents for row in rows))
    return WageratioBoard(tuple(judged),
                       wageratio_binding_line.wageratio_line_name,
                       wageratio_overall,
                       sum(line.wageratio_line_gap_cents for line in judged))


def wageratio_summary(board: WageratioBoard) -> WageratioSummary:
    """Headline verdict: overall rate against the declared floor."""
    wageratio_headline = ("wageratio_summary_strong"
                         if board.wageratio_overall_bp >= 7000
                         else "wageratio_summary_watch")
    return WageratioSummary(wageratio_headline, board.wageratio_binding,
                        board.wageratio_overall_bp)
