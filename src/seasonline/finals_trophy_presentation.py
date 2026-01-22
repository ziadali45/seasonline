"""Trophy presentation timing against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PresentationclockBoard", "PresentationclockLine", "PresentationclockRow",
           "PresentationclockSummary", "presentationclock_board", "presentationclock_summary")


class PresentationclockRow(NamedTuple):
    """Declared trophy presentation timing against plan facts for one row."""

    presentationclock_row_name: str
    presentationclock_row_planned_minutes: int
    presentationclock_row_actual_minutes: int


class PresentationclockLine(NamedTuple):
    """Judged trophy presentation timing against plan line for one row."""

    presentationclock_line_name: str
    presentationclock_line_planned_minutes: int
    presentationclock_line_actual_minutes: int
    presentationclock_line_rate_bp: int
    presentationclock_line_variance: int
    presentationclock_line_verdict: str


class PresentationclockBoard(NamedTuple):
    """All trophy presentation timing against plan lines with the binding row named."""

    presentationclock_lines: tuple[PresentationclockLine, ...]
    presentationclock_binding: str
    presentationclock_overall_bp: int
    presentationclock_total_variance: int


class PresentationclockSummary(NamedTuple):
    """Headline trophy presentation timing against plan summary for operators."""

    presentationclock_summary_verdict: str
    presentationclock_summary_binding: str
    presentationclock_summary_overall_bp: int


def presentationclock_board(rows: Sequence[PresentationclockRow], *,
                   presentationclock_floor_bp: int = 10000) -> PresentationclockBoard:
    """Judge trophy presentation timing against plan row by row against the floor."""
    presentationclock_judged = judge_board(
        tuple((row.presentationclock_row_name, row.presentationclock_row_planned_minutes,
               row.presentationclock_row_actual_minutes) for row in rows),
        floor_bp=presentationclock_floor_bp,
        verdicts=("presentationclock_early", "presentationclock_late", "presentationclock_ready"),
        prefix="presentationclock", against_plan=True)
    return PresentationclockBoard(
        tuple(PresentationclockLine(*line) for line in presentationclock_judged.judged_lines),
        presentationclock_judged.judged_binding, presentationclock_judged.judged_overall_bp,
        presentationclock_judged.judged_total_diff)


def presentationclock_summary(board: PresentationclockBoard, *,
                   presentationclock_floor_bp: int = 10000) -> PresentationclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PresentationclockSummary(
        summary_verdict("presentationclock", board.presentationclock_overall_bp,
                        presentationclock_floor_bp),
        board.presentationclock_binding, board.presentationclock_overall_bp)
