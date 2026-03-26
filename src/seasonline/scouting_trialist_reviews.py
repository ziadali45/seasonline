"""Trialist review completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TrialreviewBoard", "TrialreviewLine", "TrialreviewRow",
           "TrialreviewSummary", "trialreview_board", "trialreview_summary")


class TrialreviewRow(NamedTuple):
    """Declared trialist review completion against plan facts for one row."""

    trialreview_row_name: str
    trialreview_row_planned_reviews: int
    trialreview_row_held_reviews: int


class TrialreviewLine(NamedTuple):
    """Judged trialist review completion against plan line for one row."""

    trialreview_line_name: str
    trialreview_line_planned_reviews: int
    trialreview_line_held_reviews: int
    trialreview_line_rate_bp: int
    trialreview_line_variance: int
    trialreview_line_verdict: str


class TrialreviewBoard(NamedTuple):
    """All trialist review completion against plan lines with the binding row named."""

    trialreview_lines: tuple[TrialreviewLine, ...]
    trialreview_binding: str
    trialreview_overall_bp: int
    trialreview_total_variance: int


class TrialreviewSummary(NamedTuple):
    """Headline trialist review completion against plan summary for operators."""

    trialreview_summary_verdict: str
    trialreview_summary_binding: str
    trialreview_summary_overall_bp: int


def trialreview_board(rows: Sequence[TrialreviewRow], *,
                   trialreview_floor_bp: int = 10000) -> TrialreviewBoard:
    """Judge trialist review completion against plan row by row against the floor."""
    trialreview_judged = judge_board(
        tuple((row.trialreview_row_name, row.trialreview_row_planned_reviews,
               row.trialreview_row_held_reviews) for row in rows),
        floor_bp=trialreview_floor_bp,
        verdicts=("trialreview_missed", "trialreview_partial", "trialreview_held"),
        prefix="trialreview", against_plan=True)
    return TrialreviewBoard(
        tuple(TrialreviewLine(*line) for line in trialreview_judged.judged_lines),
        trialreview_judged.judged_binding, trialreview_judged.judged_overall_bp,
        trialreview_judged.judged_total_diff)


def trialreview_summary(board: TrialreviewBoard, *,
                   trialreview_floor_bp: int = 10000) -> TrialreviewSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TrialreviewSummary(
        summary_verdict("trialreview", board.trialreview_overall_bp,
                        trialreview_floor_bp),
        board.trialreview_binding, board.trialreview_overall_bp)
