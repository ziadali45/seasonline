"""Set piece drill completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SetpiecedrillBoard", "SetpiecedrillLine", "SetpiecedrillRow",
           "SetpiecedrillSummary", "setpiecedrill_board", "setpiecedrill_summary")


class SetpiecedrillRow(NamedTuple):
    """Declared set piece drill completion against plan facts for one row."""

    setpiecedrill_row_name: str
    setpiecedrill_row_planned_drills: int
    setpiecedrill_row_completed_drills: int


class SetpiecedrillLine(NamedTuple):
    """Judged set piece drill completion against plan line for one row."""

    setpiecedrill_line_name: str
    setpiecedrill_line_planned_drills: int
    setpiecedrill_line_completed_drills: int
    setpiecedrill_line_rate_bp: int
    setpiecedrill_line_variance: int
    setpiecedrill_line_verdict: str


class SetpiecedrillBoard(NamedTuple):
    """All set piece drill completion against plan lines with the binding row named."""

    setpiecedrill_lines: tuple[SetpiecedrillLine, ...]
    setpiecedrill_binding: str
    setpiecedrill_overall_bp: int
    setpiecedrill_total_variance: int


class SetpiecedrillSummary(NamedTuple):
    """Headline set piece drill completion against plan summary for operators."""

    setpiecedrill_summary_verdict: str
    setpiecedrill_summary_binding: str
    setpiecedrill_summary_overall_bp: int


def setpiecedrill_board(rows: Sequence[SetpiecedrillRow], *,
                   setpiecedrill_floor_bp: int = 10000) -> SetpiecedrillBoard:
    """Judge set piece drill completion against plan row by row against the floor."""
    setpiecedrill_judged = judge_board(
        tuple((row.setpiecedrill_row_name, row.setpiecedrill_row_planned_drills,
               row.setpiecedrill_row_completed_drills) for row in rows),
        floor_bp=setpiecedrill_floor_bp,
        verdicts=("setpiecedrill_missed", "setpiecedrill_partial", "setpiecedrill_complete"),
        prefix="setpiecedrill", against_plan=True)
    return SetpiecedrillBoard(
        tuple(SetpiecedrillLine(*line) for line in setpiecedrill_judged.judged_lines),
        setpiecedrill_judged.judged_binding, setpiecedrill_judged.judged_overall_bp,
        setpiecedrill_judged.judged_total_diff)


def setpiecedrill_summary(board: SetpiecedrillBoard, *,
                   setpiecedrill_floor_bp: int = 10000) -> SetpiecedrillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SetpiecedrillSummary(
        summary_verdict("setpiecedrill", board.setpiecedrill_overall_bp,
                        setpiecedrill_floor_bp),
        board.setpiecedrill_binding, board.setpiecedrill_overall_bp)
