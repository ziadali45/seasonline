"""Safeguarding case closure by category.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("CaseclosureBoard", "CaseclosureLine", "CaseclosureRow",
           "CaseclosureSummary", "caseclosure_board", "caseclosure_summary")


class CaseclosureRow(NamedTuple):
    """Declared safeguarding case closure by category facts for one row."""

    caseclosure_row_name: str
    caseclosure_row_opened: int
    caseclosure_row_closed: int


class CaseclosureLine(NamedTuple):
    """Judged safeguarding case closure by category line for one row."""

    caseclosure_line_name: str
    caseclosure_line_opened: int
    caseclosure_line_closed: int
    caseclosure_line_rate_bp: int
    caseclosure_line_shortfall: int
    caseclosure_line_verdict: str


class CaseclosureBoard(NamedTuple):
    """All safeguarding case closure by category lines with the binding row named."""

    caseclosure_lines: tuple[CaseclosureLine, ...]
    caseclosure_binding: str
    caseclosure_overall_bp: int
    caseclosure_total_shortfall: int


class CaseclosureSummary(NamedTuple):
    """Headline safeguarding case closure by category summary for operators."""

    caseclosure_summary_verdict: str
    caseclosure_summary_binding: str
    caseclosure_summary_overall_bp: int


def caseclosure_board(rows: Sequence[CaseclosureRow], *,
                   caseclosure_floor_bp: int = 8000) -> CaseclosureBoard:
    """Judge safeguarding case closure by category row by row against the floor."""
    refuse_empty(rows, "caseclosure_no_rows", "no caseclosure rows declared")
    refuse_range(caseclosure_floor_bp, 0, 10000, "caseclosure_floor_range",
                 "caseclosure floor", " basis points")
    judged: list[CaseclosureLine] = []
    for row in rows:
        refuse_negative("caseclosure_count_negative",
                        f"caseclosure row {row.caseclosure_row_name!r}",
                        row.caseclosure_row_opened, row.caseclosure_row_closed)
        caseclosure_rate = basis_points_of(row.caseclosure_row_closed,
                                        row.caseclosure_row_opened)
        caseclosure_diff = (row.caseclosure_row_opened
                         - row.caseclosure_row_closed)
        caseclosure_verdict = (
            "caseclosure_open" if not row.caseclosure_row_opened
            else "caseclosure_slow" if caseclosure_rate < caseclosure_floor_bp
            else "caseclosure_closing")
        judged.append(CaseclosureLine(row.caseclosure_row_name,
                                row.caseclosure_row_opened,
                                row.caseclosure_row_closed, caseclosure_rate,
                                caseclosure_diff, caseclosure_verdict))
    caseclosure_binding_line = max(
        judged, key=lambda line: line.caseclosure_line_shortfall)
    caseclosure_overall = basis_points_of(rows[-1].caseclosure_row_closed,
                                       rows[0].caseclosure_row_opened)
    return CaseclosureBoard(tuple(judged),
                       caseclosure_binding_line.caseclosure_line_name,
                       caseclosure_overall,
                       sum(line.caseclosure_line_shortfall for line in judged))


def caseclosure_summary(board: CaseclosureBoard) -> CaseclosureSummary:
    """Headline verdict: overall rate against the declared floor."""
    caseclosure_headline = ("caseclosure_summary_strong"
                         if board.caseclosure_overall_bp >= 8000
                         else "caseclosure_summary_watch")
    return CaseclosureSummary(caseclosure_headline, board.caseclosure_binding,
                        board.caseclosure_overall_bp)
