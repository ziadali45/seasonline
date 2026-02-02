"""Youth breakthrough rate by academy cohort.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("BreakthroughBoard", "BreakthroughLine", "BreakthroughRow",
           "BreakthroughSummary", "breakthrough_board", "breakthrough_summary")


class BreakthroughRow(NamedTuple):
    """Declared youth breakthrough rate by academy cohort facts for one row."""

    breakthrough_row_name: str
    breakthrough_row_scholars: int
    breakthrough_row_debutants: int


class BreakthroughLine(NamedTuple):
    """Judged youth breakthrough rate by academy cohort line for one row."""

    breakthrough_line_name: str
    breakthrough_line_scholars: int
    breakthrough_line_debutants: int
    breakthrough_line_rate_bp: int
    breakthrough_line_shortfall: int
    breakthrough_line_verdict: str


class BreakthroughBoard(NamedTuple):
    """All youth breakthrough rate by academy cohort lines with the binding row named."""

    breakthrough_lines: tuple[BreakthroughLine, ...]
    breakthrough_binding: str
    breakthrough_overall_bp: int
    breakthrough_total_shortfall: int


class BreakthroughSummary(NamedTuple):
    """Headline youth breakthrough rate by academy cohort summary for operators."""

    breakthrough_summary_verdict: str
    breakthrough_summary_binding: str
    breakthrough_summary_overall_bp: int


def breakthrough_board(rows: Sequence[BreakthroughRow], *,
                   breakthrough_floor_bp: int = 2000) -> BreakthroughBoard:
    """Judge youth breakthrough rate by academy cohort row by row against the floor."""
    breakthrough_judged = judge_board(
        tuple((row.breakthrough_row_name, row.breakthrough_row_scholars,
               row.breakthrough_row_debutants) for row in rows),
        floor_bp=breakthrough_floor_bp,
        verdicts=("breakthrough_absent", "breakthrough_narrow", "breakthrough_flowing"),
        prefix="breakthrough", end_to_end=True)
    return BreakthroughBoard(
        tuple(BreakthroughLine(*line) for line in breakthrough_judged.judged_lines),
        breakthrough_judged.judged_binding, breakthrough_judged.judged_overall_bp,
        breakthrough_judged.judged_total_diff)


def breakthrough_summary(board: BreakthroughBoard, *,
                   breakthrough_floor_bp: int = 2000) -> BreakthroughSummary:
    """Headline verdict: overall rate against the declared floor."""
    return BreakthroughSummary(
        summary_verdict("breakthrough", board.breakthrough_overall_bp,
                        breakthrough_floor_bp),
        board.breakthrough_binding, board.breakthrough_overall_bp)
