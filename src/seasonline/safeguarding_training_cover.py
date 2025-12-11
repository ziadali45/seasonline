"""Safeguarding training cover by staff group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "trainingcover_no_rows", "no trainingcover rows declared")
    refuse_range(trainingcover_floor_bp, 0, 10000, "trainingcover_floor_range",
                 "trainingcover floor", " basis points")
    judged: list[TrainingcoverLine] = []
    for row in rows:
        refuse_negative("trainingcover_count_negative",
                        f"trainingcover row {row.trainingcover_row_name!r}",
                        row.trainingcover_row_staff, row.trainingcover_row_trained)
        trainingcover_rate = basis_points_of(row.trainingcover_row_trained,
                                        row.trainingcover_row_staff)
        trainingcover_diff = (row.trainingcover_row_staff
                         - row.trainingcover_row_trained)
        trainingcover_verdict = (
            "trainingcover_untrained" if not row.trainingcover_row_staff
            else "trainingcover_gaps" if trainingcover_rate < trainingcover_floor_bp
            else "trainingcover_complete")
        judged.append(TrainingcoverLine(row.trainingcover_row_name,
                                row.trainingcover_row_staff,
                                row.trainingcover_row_trained, trainingcover_rate,
                                trainingcover_diff, trainingcover_verdict))
    trainingcover_binding_line = max(
        judged, key=lambda line: line.trainingcover_line_failed)
    trainingcover_overall = basis_points_of(
        sum(row.trainingcover_row_trained for row in rows),
        sum(row.trainingcover_row_staff for row in rows))
    return TrainingcoverBoard(tuple(judged),
                       trainingcover_binding_line.trainingcover_line_name,
                       trainingcover_overall,
                       sum(line.trainingcover_line_failed for line in judged))


def trainingcover_summary(board: TrainingcoverBoard) -> TrainingcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    trainingcover_headline = ("trainingcover_summary_strong"
                         if board.trainingcover_overall_bp >= 9500
                         else "trainingcover_summary_watch")
    return TrainingcoverSummary(trainingcover_headline, board.trainingcover_binding,
                        board.trainingcover_overall_bp)
