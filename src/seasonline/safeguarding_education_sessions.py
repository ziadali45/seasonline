"""Safeguarding education session completion.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("EducationcoverBoard", "EducationcoverLine", "EducationcoverRow",
           "EducationcoverSummary", "educationcover_board", "educationcover_summary")


class EducationcoverRow(NamedTuple):
    """Declared safeguarding education session completion facts for one row."""

    educationcover_row_name: str
    educationcover_row_sessions: int
    educationcover_row_completed: int


class EducationcoverLine(NamedTuple):
    """Judged safeguarding education session completion line for one row."""

    educationcover_line_name: str
    educationcover_line_sessions: int
    educationcover_line_completed: int
    educationcover_line_rate_bp: int
    educationcover_line_failed: int
    educationcover_line_verdict: str


class EducationcoverBoard(NamedTuple):
    """All safeguarding education session completion lines with the binding row named."""

    educationcover_lines: tuple[EducationcoverLine, ...]
    educationcover_binding: str
    educationcover_overall_bp: int
    educationcover_total_failed: int


class EducationcoverSummary(NamedTuple):
    """Headline safeguarding education session completion summary for operators."""

    educationcover_summary_verdict: str
    educationcover_summary_binding: str
    educationcover_summary_overall_bp: int


def educationcover_board(rows: Sequence[EducationcoverRow], *,
                   educationcover_floor_bp: int = 9000) -> EducationcoverBoard:
    """Judge safeguarding education session completion row by row against the floor."""
    educationcover_judged = judge_board(
        tuple((row.educationcover_row_name, row.educationcover_row_sessions,
               row.educationcover_row_completed) for row in rows),
        floor_bp=educationcover_floor_bp,
        verdicts=("educationcover_missed", "educationcover_patchy", "educationcover_complete"),
        prefix="educationcover")
    return EducationcoverBoard(
        tuple(EducationcoverLine(*line) for line in educationcover_judged.judged_lines),
        educationcover_judged.judged_binding, educationcover_judged.judged_overall_bp,
        educationcover_judged.judged_total_diff)


def educationcover_summary(board: EducationcoverBoard, *,
                   educationcover_floor_bp: int = 9000) -> EducationcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return EducationcoverSummary(
        summary_verdict("educationcover", board.educationcover_overall_bp,
                        educationcover_floor_bp),
        board.educationcover_binding, board.educationcover_overall_bp)
