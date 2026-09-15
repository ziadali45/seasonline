"""Defibrillator readiness checks against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DefibcheckBoard", "DefibcheckLine", "DefibcheckRow",
           "DefibcheckSummary", "defibcheck_board", "defibcheck_summary")


class DefibcheckRow(NamedTuple):
    """Declared defibrillator readiness checks against plan facts for one row."""

    defibcheck_row_name: str
    defibcheck_row_planned_checks: int
    defibcheck_row_passed_checks: int


class DefibcheckLine(NamedTuple):
    """Judged defibrillator readiness checks against plan line for one row."""

    defibcheck_line_name: str
    defibcheck_line_planned_checks: int
    defibcheck_line_passed_checks: int
    defibcheck_line_rate_bp: int
    defibcheck_line_variance: int
    defibcheck_line_verdict: str


class DefibcheckBoard(NamedTuple):
    """All defibrillator readiness checks against plan lines with the binding row named."""

    defibcheck_lines: tuple[DefibcheckLine, ...]
    defibcheck_binding: str
    defibcheck_overall_bp: int
    defibcheck_total_variance: int


class DefibcheckSummary(NamedTuple):
    """Headline defibrillator readiness checks against plan summary for operators."""

    defibcheck_summary_verdict: str
    defibcheck_summary_binding: str
    defibcheck_summary_overall_bp: int


def defibcheck_board(rows: Sequence[DefibcheckRow], *,
                   defibcheck_floor_bp: int = 10000) -> DefibcheckBoard:
    """Judge defibrillator readiness checks against plan row by row against the floor."""
    defibcheck_judged = judge_board(
        tuple((row.defibcheck_row_name, row.defibcheck_row_planned_checks,
               row.defibcheck_row_passed_checks) for row in rows),
        floor_bp=defibcheck_floor_bp,
        verdicts=("defibcheck_failed", "defibcheck_partial", "defibcheck_passed"),
        prefix="defibcheck", against_plan=True)
    return DefibcheckBoard(
        tuple(DefibcheckLine(*line) for line in defibcheck_judged.judged_lines),
        defibcheck_judged.judged_binding, defibcheck_judged.judged_overall_bp,
        defibcheck_judged.judged_total_diff)


def defibcheck_summary(board: DefibcheckBoard, *,
                   defibcheck_floor_bp: int = 10000) -> DefibcheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DefibcheckSummary(
        summary_verdict("defibcheck", board.defibcheck_overall_bp,
                        defibcheck_floor_bp),
        board.defibcheck_binding, board.defibcheck_overall_bp)
