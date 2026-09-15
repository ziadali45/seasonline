"""Rehabilitation milestone completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("RehabmilestoneBoard", "RehabmilestoneLine", "RehabmilestoneRow",
           "RehabmilestoneSummary", "rehabmilestone_board", "rehabmilestone_summary")


class RehabmilestoneRow(NamedTuple):
    """Declared rehabilitation milestone completion against plan facts for one row."""

    rehabmilestone_row_name: str
    rehabmilestone_row_planned_milestones: int
    rehabmilestone_row_met_milestones: int


class RehabmilestoneLine(NamedTuple):
    """Judged rehabilitation milestone completion against plan line for one row."""

    rehabmilestone_line_name: str
    rehabmilestone_line_planned_milestones: int
    rehabmilestone_line_met_milestones: int
    rehabmilestone_line_rate_bp: int
    rehabmilestone_line_variance: int
    rehabmilestone_line_verdict: str


class RehabmilestoneBoard(NamedTuple):
    """All rehabilitation milestone completion against plan lines with the binding row named."""

    rehabmilestone_lines: tuple[RehabmilestoneLine, ...]
    rehabmilestone_binding: str
    rehabmilestone_overall_bp: int
    rehabmilestone_total_variance: int


class RehabmilestoneSummary(NamedTuple):
    """Headline rehabilitation milestone completion against plan summary for operators."""

    rehabmilestone_summary_verdict: str
    rehabmilestone_summary_binding: str
    rehabmilestone_summary_overall_bp: int


def rehabmilestone_board(rows: Sequence[RehabmilestoneRow], *,
                   rehabmilestone_floor_bp: int = 10000) -> RehabmilestoneBoard:
    """Judge rehabilitation milestone completion against plan row by row against the floor."""
    rehabmilestone_judged = judge_board(
        tuple((row.rehabmilestone_row_name, row.rehabmilestone_row_planned_milestones,
               row.rehabmilestone_row_met_milestones) for row in rows),
        floor_bp=rehabmilestone_floor_bp,
        verdicts=("rehabmilestone_missed", "rehabmilestone_partial", "rehabmilestone_met"),
        prefix="rehabmilestone", against_plan=True)
    return RehabmilestoneBoard(
        tuple(RehabmilestoneLine(*line) for line in rehabmilestone_judged.judged_lines),
        rehabmilestone_judged.judged_binding, rehabmilestone_judged.judged_overall_bp,
        rehabmilestone_judged.judged_total_diff)


def rehabmilestone_summary(board: RehabmilestoneBoard, *,
                   rehabmilestone_floor_bp: int = 10000) -> RehabmilestoneSummary:
    """Headline verdict: overall rate against the declared floor."""
    return RehabmilestoneSummary(
        summary_verdict("rehabmilestone", board.rehabmilestone_overall_bp,
                        rehabmilestone_floor_bp),
        board.rehabmilestone_binding, board.rehabmilestone_overall_bp)
