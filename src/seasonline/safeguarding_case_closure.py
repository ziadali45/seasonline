"""Safeguarding case closure by category.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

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
    caseclosure_judged = judge_board(
        tuple((row.caseclosure_row_name, row.caseclosure_row_opened,
               row.caseclosure_row_closed) for row in rows),
        floor_bp=caseclosure_floor_bp,
        verdicts=("caseclosure_open", "caseclosure_slow", "caseclosure_closing"),
        prefix="caseclosure", end_to_end=True)
    return CaseclosureBoard(
        tuple(CaseclosureLine(*line) for line in caseclosure_judged.judged_lines),
        caseclosure_judged.judged_binding, caseclosure_judged.judged_overall_bp,
        caseclosure_judged.judged_total_diff)


def caseclosure_summary(board: CaseclosureBoard, *,
                   caseclosure_floor_bp: int = 8000) -> CaseclosureSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CaseclosureSummary(
        summary_verdict("caseclosure", board.caseclosure_overall_bp,
                        caseclosure_floor_bp),
        board.caseclosure_binding, board.caseclosure_overall_bp)
