"""Catering margin against sales by outlet.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CateringmarginBoard", "CateringmarginLine", "CateringmarginRow",
           "CateringmarginSummary", "cateringmargin_board", "cateringmargin_summary")


class CateringmarginRow(NamedTuple):
    """Declared catering margin against sales by outlet facts for one row."""

    cateringmargin_row_name: str
    cateringmargin_row_sales_cents: int
    cateringmargin_row_margin_cents: int


class CateringmarginLine(NamedTuple):
    """Judged catering margin against sales by outlet line for one row."""

    cateringmargin_line_name: str
    cateringmargin_line_sales_cents: int
    cateringmargin_line_margin_cents: int
    cateringmargin_line_rate_bp: int
    cateringmargin_line_gap_cents: int
    cateringmargin_line_verdict: str


class CateringmarginBoard(NamedTuple):
    """All catering margin against sales by outlet lines with the binding row named."""

    cateringmargin_lines: tuple[CateringmarginLine, ...]
    cateringmargin_binding: str
    cateringmargin_overall_bp: int
    cateringmargin_total_gap_cents: int


class CateringmarginSummary(NamedTuple):
    """Headline catering margin against sales by outlet summary for operators."""

    cateringmargin_summary_verdict: str
    cateringmargin_summary_binding: str
    cateringmargin_summary_overall_bp: int


def cateringmargin_board(rows: Sequence[CateringmarginRow], *,
                   cateringmargin_floor_bp: int = 6000) -> CateringmarginBoard:
    """Judge catering margin against sales by outlet row by row against the floor."""
    refuse_empty(rows, "cateringmargin_no_rows", "no cateringmargin rows declared")
    refuse_range(cateringmargin_floor_bp, 0, 10000, "cateringmargin_floor_range",
                 "cateringmargin floor", " basis points")
    judged: list[CateringmarginLine] = []
    for row in rows:
        refuse_negative("cateringmargin_count_negative",
                        f"cateringmargin row {row.cateringmargin_row_name!r}",
                        row.cateringmargin_row_sales_cents, row.cateringmargin_row_margin_cents)
        cateringmargin_rate = basis_points_of(row.cateringmargin_row_margin_cents,
                                        row.cateringmargin_row_sales_cents)
        cateringmargin_diff = (row.cateringmargin_row_sales_cents
                         - row.cateringmargin_row_margin_cents)
        cateringmargin_verdict = (
            "cateringmargin_closed" if not row.cateringmargin_row_sales_cents
            else "cateringmargin_thin" if cateringmargin_rate < cateringmargin_floor_bp
            else "cateringmargin_healthy")
        judged.append(CateringmarginLine(row.cateringmargin_row_name,
                                row.cateringmargin_row_sales_cents,
                                row.cateringmargin_row_margin_cents, cateringmargin_rate,
                                cateringmargin_diff, cateringmargin_verdict))
    cateringmargin_binding_line = max(
        judged, key=lambda line: line.cateringmargin_line_gap_cents)
    cateringmargin_overall = basis_points_of(
        sum(row.cateringmargin_row_margin_cents for row in rows),
        sum(row.cateringmargin_row_sales_cents for row in rows))
    return CateringmarginBoard(tuple(judged),
                       cateringmargin_binding_line.cateringmargin_line_name,
                       cateringmargin_overall,
                       sum(line.cateringmargin_line_gap_cents for line in judged))


def cateringmargin_summary(board: CateringmarginBoard) -> CateringmarginSummary:
    """Headline verdict: overall rate against the declared floor."""
    cateringmargin_headline = ("cateringmargin_summary_strong"
                         if board.cateringmargin_overall_bp >= 6000
                         else "cateringmargin_summary_watch")
    return CateringmarginSummary(cateringmargin_headline, board.cateringmargin_binding,
                        board.cateringmargin_overall_bp)
