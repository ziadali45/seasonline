"""Training pitch session delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TrainingsessionBoard", "TrainingsessionLine", "TrainingsessionRow",
           "TrainingsessionSummary", "trainingsession_board", "trainingsession_summary")


class TrainingsessionRow(NamedTuple):
    """Declared training pitch session delivery against plan facts for one row."""

    trainingsession_row_name: str
    trainingsession_row_planned_sessions: int
    trainingsession_row_delivered_sessions: int


class TrainingsessionLine(NamedTuple):
    """Judged training pitch session delivery against plan line for one row."""

    trainingsession_line_name: str
    trainingsession_line_planned_sessions: int
    trainingsession_line_delivered_sessions: int
    trainingsession_line_rate_bp: int
    trainingsession_line_variance: int
    trainingsession_line_verdict: str


class TrainingsessionBoard(NamedTuple):
    """All training pitch session delivery against plan lines with the binding row named."""

    trainingsession_lines: tuple[TrainingsessionLine, ...]
    trainingsession_binding: str
    trainingsession_overall_bp: int
    trainingsession_total_variance: int


class TrainingsessionSummary(NamedTuple):
    """Headline training pitch session delivery against plan summary for operators."""

    trainingsession_summary_verdict: str
    trainingsession_summary_binding: str
    trainingsession_summary_overall_bp: int


def trainingsession_board(rows: Sequence[TrainingsessionRow], *,
                   trainingsession_floor_bp: int = 10000) -> TrainingsessionBoard:
    """Judge training pitch session delivery against plan row by row against the floor."""
    trainingsession_judged = judge_board(
        tuple((row.trainingsession_row_name, row.trainingsession_row_planned_sessions,
               row.trainingsession_row_delivered_sessions) for row in rows),
        floor_bp=trainingsession_floor_bp,
        verdicts=("trainingsession_missed", "trainingsession_partial", "trainingsession_delivered"),
        prefix="trainingsession", against_plan=True)
    return TrainingsessionBoard(
        tuple(TrainingsessionLine(*line) for line in trainingsession_judged.judged_lines),
        trainingsession_judged.judged_binding, trainingsession_judged.judged_overall_bp,
        trainingsession_judged.judged_total_diff)


def trainingsession_summary(board: TrainingsessionBoard, *,
                   trainingsession_floor_bp: int = 10000) -> TrainingsessionSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TrainingsessionSummary(
        summary_verdict("trainingsession", board.trainingsession_overall_bp,
                        trainingsession_floor_bp),
        board.trainingsession_binding, board.trainingsession_overall_bp)
