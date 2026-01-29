"""Safeguarding training cover by staff group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("TrainingcoverBoard", "TrainingcoverLine", "TrainingcoverRow",
           "TrainingcoverSummary", "trainingcover_board", "trainingcover_summary")


class TrainingcoverRow(NamedTuple):
    """Declared safeguarding training cover by staff group facts for one row."""

    trainingcover_row_name: str
    trainingcover_row_staff: int
    trainingcover_row_trained: int


class TrainingcoverLine(NamedTuple):
    """Judged safeguarding training cover by staff group line for one row."""

    trainingcover_line_name: str
    trainingcover_line_staff: int
    trainingcover_line_trained: int
    trainingcover_line_rate_bp: int
    trainingcover_line_failed: int
    trainingcover_line_verdict: str


class TrainingcoverBoard(NamedTuple):
    """All safeguarding training cover by staff group lines with the binding row named."""

    trainingcover_lines: tuple[TrainingcoverLine, ...]
    trainingcover_binding: str
    trainingcover_overall_bp: int
    trainingcover_total_failed: int


class TrainingcoverSummary(NamedTuple):
    """Headline safeguarding training cover by staff group summary for operators."""

    trainingcover_summary_verdict: str
    trainingcover_summary_binding: str
    trainingcover_summary_overall_bp: int


def trainingcover_board(rows: Sequence[TrainingcoverRow], *,
                   trainingcover_floor_bp: int = 9500) -> TrainingcoverBoard:
    """Judge safeguarding training cover by staff group row by row against the floor."""
    trainingcover_judged = judge_board(
        tuple((row.trainingcover_row_name, row.trainingcover_row_staff,
               row.trainingcover_row_trained) for row in rows),
        floor_bp=trainingcover_floor_bp,
        verdicts=("trainingcover_untrained", "trainingcover_gaps", "trainingcover_complete"),
        prefix="trainingcover")
    return TrainingcoverBoard(
        tuple(TrainingcoverLine(*line) for line in trainingcover_judged.judged_lines),
        trainingcover_judged.judged_binding, trainingcover_judged.judged_overall_bp,
        trainingcover_judged.judged_total_diff)


def trainingcover_summary(board: TrainingcoverBoard, *,
                   trainingcover_floor_bp: int = 9500) -> TrainingcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return TrainingcoverSummary(
        summary_verdict("trainingcover", board.trainingcover_overall_bp,
                        trainingcover_floor_bp),
        board.trainingcover_binding, board.trainingcover_overall_bp)
