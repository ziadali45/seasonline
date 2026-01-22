"""Academy cost recovery by age group.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AcademycostBoard", "AcademycostLine", "AcademycostRow",
           "AcademycostSummary", "academycost_board", "academycost_summary")


class AcademycostRow(NamedTuple):
    """Declared academy cost recovery by age group facts for one row."""

    academycost_row_name: str
    academycost_row_cost_cents: int
    academycost_row_recovered_cents: int


class AcademycostLine(NamedTuple):
    """Judged academy cost recovery by age group line for one row."""

    academycost_line_name: str
    academycost_line_cost_cents: int
    academycost_line_recovered_cents: int
    academycost_line_rate_bp: int
    academycost_line_gap_cents: int
    academycost_line_verdict: str


class AcademycostBoard(NamedTuple):
    """All academy cost recovery by age group lines with the binding row named."""

    academycost_lines: tuple[AcademycostLine, ...]
    academycost_binding: str
    academycost_overall_bp: int
    academycost_total_gap_cents: int


class AcademycostSummary(NamedTuple):
    """Headline academy cost recovery by age group summary for operators."""

    academycost_summary_verdict: str
    academycost_summary_binding: str
    academycost_summary_overall_bp: int


def academycost_board(rows: Sequence[AcademycostRow], *,
                   academycost_floor_bp: int = 6000) -> AcademycostBoard:
    """Judge academy cost recovery by age group row by row against the floor."""
    academycost_judged = judge_board(
        tuple((row.academycost_row_name, row.academycost_row_cost_cents,
               row.academycost_row_recovered_cents) for row in rows),
        floor_bp=academycost_floor_bp,
        verdicts=("academycost_unfunded", "academycost_subsidised", "academycost_recovering"),
        prefix="academycost")
    return AcademycostBoard(
        tuple(AcademycostLine(*line) for line in academycost_judged.judged_lines),
        academycost_judged.judged_binding, academycost_judged.judged_overall_bp,
        academycost_judged.judged_total_diff)


def academycost_summary(board: AcademycostBoard, *,
                   academycost_floor_bp: int = 6000) -> AcademycostSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AcademycostSummary(
        summary_verdict("academycost", board.academycost_overall_bp,
                        academycost_floor_bp),
        board.academycost_binding, board.academycost_overall_bp)
