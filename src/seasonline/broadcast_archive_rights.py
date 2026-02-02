"""Archive rights clearance by era.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("RightscoverBoard", "RightscoverLine", "RightscoverRow",
           "RightscoverSummary", "rightscover_board", "rightscover_summary")


class RightscoverRow(NamedTuple):
    """Declared archive rights clearance by era facts for one row."""

    rightscover_row_name: str
    rightscover_row_matches: int
    rightscover_row_cleared: int


class RightscoverLine(NamedTuple):
    """Judged archive rights clearance by era line for one row."""

    rightscover_line_name: str
    rightscover_line_matches: int
    rightscover_line_cleared: int
    rightscover_line_rate_bp: int
    rightscover_line_shortfall: int
    rightscover_line_verdict: str


class RightscoverBoard(NamedTuple):
    """All archive rights clearance by era lines with the binding row named."""

    rightscover_lines: tuple[RightscoverLine, ...]
    rightscover_binding: str
    rightscover_overall_bp: int
    rightscover_total_shortfall: int


class RightscoverSummary(NamedTuple):
    """Headline archive rights clearance by era summary for operators."""

    rightscover_summary_verdict: str
    rightscover_summary_binding: str
    rightscover_summary_overall_bp: int


def rightscover_board(rows: Sequence[RightscoverRow], *,
                   rightscover_floor_bp: int = 8500) -> RightscoverBoard:
    """Judge archive rights clearance by era row by row against the floor."""
    rightscover_judged = judge_board(
        tuple((row.rightscover_row_name, row.rightscover_row_matches,
               row.rightscover_row_cleared) for row in rows),
        floor_bp=rightscover_floor_bp,
        verdicts=("rightscover_uncleared", "rightscover_partial", "rightscover_cleared"),
        prefix="rightscover", end_to_end=True)
    return RightscoverBoard(
        tuple(RightscoverLine(*line) for line in rightscover_judged.judged_lines),
        rightscover_judged.judged_binding, rightscover_judged.judged_overall_bp,
        rightscover_judged.judged_total_diff)


def rightscover_summary(board: RightscoverBoard, *,
                   rightscover_floor_bp: int = 8500) -> RightscoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return RightscoverSummary(
        summary_verdict("rightscover", board.rightscover_overall_bp,
                        rightscover_floor_bp),
        board.rightscover_binding, board.rightscover_overall_bp)
