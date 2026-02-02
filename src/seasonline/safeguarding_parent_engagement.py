"""Parent engagement reach by age group.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ParentreachBoard", "ParentreachLine", "ParentreachRow",
           "ParentreachSummary", "parentreach_board", "parentreach_summary")


class ParentreachRow(NamedTuple):
    """Declared parent engagement reach by age group facts for one row."""

    parentreach_row_name: str
    parentreach_row_families: int
    parentreach_row_reached: int


class ParentreachLine(NamedTuple):
    """Judged parent engagement reach by age group line for one row."""

    parentreach_line_name: str
    parentreach_line_families: int
    parentreach_line_reached: int
    parentreach_line_rate_bp: int
    parentreach_line_failed: int
    parentreach_line_verdict: str


class ParentreachBoard(NamedTuple):
    """All parent engagement reach by age group lines with the binding row named."""

    parentreach_lines: tuple[ParentreachLine, ...]
    parentreach_binding: str
    parentreach_overall_bp: int
    parentreach_total_failed: int


class ParentreachSummary(NamedTuple):
    """Headline parent engagement reach by age group summary for operators."""

    parentreach_summary_verdict: str
    parentreach_summary_binding: str
    parentreach_summary_overall_bp: int


def parentreach_board(rows: Sequence[ParentreachRow], *,
                   parentreach_floor_bp: int = 7000) -> ParentreachBoard:
    """Judge parent engagement reach by age group row by row against the floor."""
    parentreach_judged = judge_board(
        tuple((row.parentreach_row_name, row.parentreach_row_families,
               row.parentreach_row_reached) for row in rows),
        floor_bp=parentreach_floor_bp,
        verdicts=("parentreach_unreached", "parentreach_partial", "parentreach_engaged"),
        prefix="parentreach")
    return ParentreachBoard(
        tuple(ParentreachLine(*line) for line in parentreach_judged.judged_lines),
        parentreach_judged.judged_binding, parentreach_judged.judged_overall_bp,
        parentreach_judged.judged_total_diff)


def parentreach_summary(board: ParentreachBoard, *,
                   parentreach_floor_bp: int = 7000) -> ParentreachSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ParentreachSummary(
        summary_verdict("parentreach", board.parentreach_overall_bp,
                        parentreach_floor_bp),
        board.parentreach_binding, board.parentreach_overall_bp)
