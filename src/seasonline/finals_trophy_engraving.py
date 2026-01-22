"""Trophy engraving turnaround against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("EngraveclockBoard", "EngraveclockLine", "EngraveclockRow",
           "EngraveclockSummary", "engraveclock_board", "engraveclock_summary")


class EngraveclockRow(NamedTuple):
    """Declared trophy engraving turnaround against plan facts for one row."""

    engraveclock_row_name: str
    engraveclock_row_planned_minutes: int
    engraveclock_row_actual_minutes: int


class EngraveclockLine(NamedTuple):
    """Judged trophy engraving turnaround against plan line for one row."""

    engraveclock_line_name: str
    engraveclock_line_planned_minutes: int
    engraveclock_line_actual_minutes: int
    engraveclock_line_rate_bp: int
    engraveclock_line_variance: int
    engraveclock_line_verdict: str


class EngraveclockBoard(NamedTuple):
    """All trophy engraving turnaround against plan lines with the binding row named."""

    engraveclock_lines: tuple[EngraveclockLine, ...]
    engraveclock_binding: str
    engraveclock_overall_bp: int
    engraveclock_total_variance: int


class EngraveclockSummary(NamedTuple):
    """Headline trophy engraving turnaround against plan summary for operators."""

    engraveclock_summary_verdict: str
    engraveclock_summary_binding: str
    engraveclock_summary_overall_bp: int


def engraveclock_board(rows: Sequence[EngraveclockRow], *,
                   engraveclock_floor_bp: int = 10000) -> EngraveclockBoard:
    """Judge trophy engraving turnaround against plan row by row against the floor."""
    engraveclock_judged = judge_board(
        tuple((row.engraveclock_row_name, row.engraveclock_row_planned_minutes,
               row.engraveclock_row_actual_minutes) for row in rows),
        floor_bp=engraveclock_floor_bp,
        verdicts=("engraveclock_early", "engraveclock_late", "engraveclock_ready"),
        prefix="engraveclock", against_plan=True)
    return EngraveclockBoard(
        tuple(EngraveclockLine(*line) for line in engraveclock_judged.judged_lines),
        engraveclock_judged.judged_binding, engraveclock_judged.judged_overall_bp,
        engraveclock_judged.judged_total_diff)


def engraveclock_summary(board: EngraveclockBoard, *,
                   engraveclock_floor_bp: int = 10000) -> EngraveclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return EngraveclockSummary(
        summary_verdict("engraveclock", board.engraveclock_overall_bp,
                        engraveclock_floor_bp),
        board.engraveclock_binding, board.engraveclock_overall_bp)
