"""Programme stall coverage against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ProgrammestallBoard", "ProgrammestallLine", "ProgrammestallRow",
           "ProgrammestallSummary", "programmestall_board", "programmestall_summary")


class ProgrammestallRow(NamedTuple):
    """Declared programme stall coverage against plan facts for one row."""

    programmestall_row_name: str
    programmestall_row_planned_stalls: int
    programmestall_row_staffed_stalls: int


class ProgrammestallLine(NamedTuple):
    """Judged programme stall coverage against plan line for one row."""

    programmestall_line_name: str
    programmestall_line_planned_stalls: int
    programmestall_line_staffed_stalls: int
    programmestall_line_rate_bp: int
    programmestall_line_variance: int
    programmestall_line_verdict: str


class ProgrammestallBoard(NamedTuple):
    """All programme stall coverage against plan lines with the binding row named."""

    programmestall_lines: tuple[ProgrammestallLine, ...]
    programmestall_binding: str
    programmestall_overall_bp: int
    programmestall_total_variance: int


class ProgrammestallSummary(NamedTuple):
    """Headline programme stall coverage against plan summary for operators."""

    programmestall_summary_verdict: str
    programmestall_summary_binding: str
    programmestall_summary_overall_bp: int


def programmestall_board(rows: Sequence[ProgrammestallRow], *,
                   programmestall_floor_bp: int = 10000) -> ProgrammestallBoard:
    """Judge programme stall coverage against plan row by row against the floor."""
    programmestall_judged = judge_board(
        tuple((row.programmestall_row_name, row.programmestall_row_planned_stalls,
               row.programmestall_row_staffed_stalls) for row in rows),
        floor_bp=programmestall_floor_bp,
        verdicts=("programmestall_dark", "programmestall_thin", "programmestall_ready"),
        prefix="programmestall", against_plan=True)
    return ProgrammestallBoard(
        tuple(ProgrammestallLine(*line) for line in programmestall_judged.judged_lines),
        programmestall_judged.judged_binding, programmestall_judged.judged_overall_bp,
        programmestall_judged.judged_total_diff)


def programmestall_summary(board: ProgrammestallBoard, *,
                   programmestall_floor_bp: int = 10000) -> ProgrammestallSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ProgrammestallSummary(
        summary_verdict("programmestall", board.programmestall_overall_bp,
                        programmestall_floor_bp),
        board.programmestall_binding, board.programmestall_overall_bp)
