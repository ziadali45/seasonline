"""Finals accreditation desk fill by zone.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AccreditationfillBoard", "AccreditationfillLine", "AccreditationfillRow",
           "AccreditationfillSummary", "accreditationfill_board", "accreditationfill_summary")


class AccreditationfillRow(NamedTuple):
    """Declared finals accreditation desk fill by zone facts for one row."""

    accreditationfill_row_name: str
    accreditationfill_row_desks: int
    accreditationfill_row_staffed: int


class AccreditationfillLine(NamedTuple):
    """Judged finals accreditation desk fill by zone line for one row."""

    accreditationfill_line_name: str
    accreditationfill_line_desks: int
    accreditationfill_line_staffed: int
    accreditationfill_line_rate_bp: int
    accreditationfill_line_spare: int
    accreditationfill_line_verdict: str


class AccreditationfillBoard(NamedTuple):
    """All finals accreditation desk fill by zone lines with the binding row named."""

    accreditationfill_lines: tuple[AccreditationfillLine, ...]
    accreditationfill_binding: str
    accreditationfill_overall_bp: int
    accreditationfill_total_spare: int


class AccreditationfillSummary(NamedTuple):
    """Headline finals accreditation desk fill by zone summary for operators."""

    accreditationfill_summary_verdict: str
    accreditationfill_summary_binding: str
    accreditationfill_summary_overall_bp: int


def accreditationfill_board(rows: Sequence[AccreditationfillRow], *,
                   accreditationfill_floor_bp: int = 9000) -> AccreditationfillBoard:
    """Judge finals accreditation desk fill by zone row by row against the floor."""
    accreditationfill_judged = judge_board(
        tuple((row.accreditationfill_row_name, row.accreditationfill_row_desks,
               row.accreditationfill_row_staffed) for row in rows),
        floor_bp=accreditationfill_floor_bp,
        verdicts=("accreditationfill_empty", "accreditationfill_thin", "accreditationfill_covered"),
        prefix="accreditationfill", binding_by_rate=True)
    return AccreditationfillBoard(
        tuple(AccreditationfillLine(*line) for line in accreditationfill_judged.judged_lines),
        accreditationfill_judged.judged_binding, accreditationfill_judged.judged_overall_bp,
        accreditationfill_judged.judged_total_diff)


def accreditationfill_summary(board: AccreditationfillBoard, *,
                   accreditationfill_floor_bp: int = 9000) -> AccreditationfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AccreditationfillSummary(
        summary_verdict("accreditationfill", board.accreditationfill_overall_bp,
                        accreditationfill_floor_bp),
        board.accreditationfill_binding, board.accreditationfill_overall_bp)
