"""Manager tenure against contract plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TenureclockBoard", "TenureclockLine", "TenureclockRow",
           "TenureclockSummary", "tenureclock_board", "tenureclock_summary")


class TenureclockRow(NamedTuple):
    """Declared manager tenure against contract plan facts for one row."""

    tenureclock_row_name: str
    tenureclock_row_contract_months: int
    tenureclock_row_served_months: int


class TenureclockLine(NamedTuple):
    """Judged manager tenure against contract plan line for one row."""

    tenureclock_line_name: str
    tenureclock_line_contract_months: int
    tenureclock_line_served_months: int
    tenureclock_line_rate_bp: int
    tenureclock_line_variance: int
    tenureclock_line_verdict: str


class TenureclockBoard(NamedTuple):
    """All manager tenure against contract plan lines with the binding row named."""

    tenureclock_lines: tuple[TenureclockLine, ...]
    tenureclock_binding: str
    tenureclock_overall_bp: int
    tenureclock_total_variance: int


class TenureclockSummary(NamedTuple):
    """Headline manager tenure against contract plan summary for operators."""

    tenureclock_summary_verdict: str
    tenureclock_summary_binding: str
    tenureclock_summary_overall_bp: int


def tenureclock_board(rows: Sequence[TenureclockRow], *,
                   tenureclock_floor_bp: int = 10000) -> TenureclockBoard:
    """Judge manager tenure against contract plan row by row against the floor."""
    tenureclock_judged = judge_board(
        tuple((row.tenureclock_row_name, row.tenureclock_row_contract_months,
               row.tenureclock_row_served_months) for row in rows),
        floor_bp=tenureclock_floor_bp,
        verdicts=("tenureclock_early_exit", "tenureclock_overrun", "tenureclock_completed"),
        prefix="tenureclock", against_plan=True)
    return TenureclockBoard(
        tuple(TenureclockLine(*line) for line in tenureclock_judged.judged_lines),
        tenureclock_judged.judged_binding, tenureclock_judged.judged_overall_bp,
        tenureclock_judged.judged_total_diff)


def tenureclock_summary(board: TenureclockBoard, *,
                   tenureclock_floor_bp: int = 10000) -> TenureclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TenureclockSummary(
        summary_verdict("tenureclock", board.tenureclock_overall_bp,
                        tenureclock_floor_bp),
        board.tenureclock_binding, board.tenureclock_overall_bp)
