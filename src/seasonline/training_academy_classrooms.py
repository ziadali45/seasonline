"""Academy classroom provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ClassroomcoverBoard", "ClassroomcoverLine", "ClassroomcoverRow",
           "ClassroomcoverSummary", "classroomcover_board", "classroomcover_summary")


class ClassroomcoverRow(NamedTuple):
    """Declared academy classroom provision against plan facts for one row."""

    classroomcover_row_name: str
    classroomcover_row_planned_rooms: int
    classroomcover_row_opened_rooms: int


class ClassroomcoverLine(NamedTuple):
    """Judged academy classroom provision against plan line for one row."""

    classroomcover_line_name: str
    classroomcover_line_planned_rooms: int
    classroomcover_line_opened_rooms: int
    classroomcover_line_rate_bp: int
    classroomcover_line_variance: int
    classroomcover_line_verdict: str


class ClassroomcoverBoard(NamedTuple):
    """All academy classroom provision against plan lines with the binding row named."""

    classroomcover_lines: tuple[ClassroomcoverLine, ...]
    classroomcover_binding: str
    classroomcover_overall_bp: int
    classroomcover_total_variance: int


class ClassroomcoverSummary(NamedTuple):
    """Headline academy classroom provision against plan summary for operators."""

    classroomcover_summary_verdict: str
    classroomcover_summary_binding: str
    classroomcover_summary_overall_bp: int


def classroomcover_board(rows: Sequence[ClassroomcoverRow], *,
                   classroomcover_floor_bp: int = 10000) -> ClassroomcoverBoard:
    """Judge academy classroom provision against plan row by row against the floor."""
    classroomcover_judged = judge_board(
        tuple((row.classroomcover_row_name, row.classroomcover_row_planned_rooms,
               row.classroomcover_row_opened_rooms) for row in rows),
        floor_bp=classroomcover_floor_bp,
        verdicts=("classroomcover_shut", "classroomcover_short", "classroomcover_open"),
        prefix="classroomcover", against_plan=True)
    return ClassroomcoverBoard(
        tuple(ClassroomcoverLine(*line) for line in classroomcover_judged.judged_lines),
        classroomcover_judged.judged_binding, classroomcover_judged.judged_overall_bp,
        classroomcover_judged.judged_total_diff)


def classroomcover_summary(board: ClassroomcoverBoard, *,
                   classroomcover_floor_bp: int = 10000) -> ClassroomcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ClassroomcoverSummary(
        summary_verdict("classroomcover", board.classroomcover_overall_bp,
                        classroomcover_floor_bp),
        board.classroomcover_binding, board.classroomcover_overall_bp)
