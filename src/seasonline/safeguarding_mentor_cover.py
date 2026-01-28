"""Youth mentor cover by age group.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MentorcoverBoard", "MentorcoverLine", "MentorcoverRow",
           "MentorcoverSummary", "mentorcover_board", "mentorcover_summary")


class MentorcoverRow(NamedTuple):
    """Declared youth mentor cover by age group facts for one row."""

    mentorcover_row_name: str
    mentorcover_row_players: int
    mentorcover_row_mentored: int


class MentorcoverLine(NamedTuple):
    """Judged youth mentor cover by age group line for one row."""

    mentorcover_line_name: str
    mentorcover_line_players: int
    mentorcover_line_mentored: int
    mentorcover_line_rate_bp: int
    mentorcover_line_spare: int
    mentorcover_line_verdict: str


class MentorcoverBoard(NamedTuple):
    """All youth mentor cover by age group lines with the binding row named."""

    mentorcover_lines: tuple[MentorcoverLine, ...]
    mentorcover_binding: str
    mentorcover_overall_bp: int
    mentorcover_total_spare: int


class MentorcoverSummary(NamedTuple):
    """Headline youth mentor cover by age group summary for operators."""

    mentorcover_summary_verdict: str
    mentorcover_summary_binding: str
    mentorcover_summary_overall_bp: int


def mentorcover_board(rows: Sequence[MentorcoverRow], *,
                   mentorcover_floor_bp: int = 9000) -> MentorcoverBoard:
    """Judge youth mentor cover by age group row by row against the floor."""
    mentorcover_judged = judge_board(
        tuple((row.mentorcover_row_name, row.mentorcover_row_players,
               row.mentorcover_row_mentored) for row in rows),
        floor_bp=mentorcover_floor_bp,
        verdicts=("mentorcover_unmentored", "mentorcover_thin", "mentorcover_supported"),
        prefix="mentorcover", binding_by_rate=True)
    return MentorcoverBoard(
        tuple(MentorcoverLine(*line) for line in mentorcover_judged.judged_lines),
        mentorcover_judged.judged_binding, mentorcover_judged.judged_overall_bp,
        mentorcover_judged.judged_total_diff)


def mentorcover_summary(board: MentorcoverBoard, *,
                   mentorcover_floor_bp: int = 9000) -> MentorcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MentorcoverSummary(
        summary_verdict("mentorcover", board.mentorcover_overall_bp,
                        mentorcover_floor_bp),
        board.mentorcover_binding, board.mentorcover_overall_bp)
