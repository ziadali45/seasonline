"""Highlights turnaround against deadline.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("HighlightclockBoard", "HighlightclockLine", "HighlightclockRow",
           "HighlightclockSummary", "highlightclock_board", "highlightclock_summary")


class HighlightclockRow(NamedTuple):
    """Declared highlights turnaround against deadline facts for one row."""

    highlightclock_row_name: str
    highlightclock_row_deadline_minutes: int
    highlightclock_row_actual_minutes: int


class HighlightclockLine(NamedTuple):
    """Judged highlights turnaround against deadline line for one row."""

    highlightclock_line_name: str
    highlightclock_line_deadline_minutes: int
    highlightclock_line_actual_minutes: int
    highlightclock_line_rate_bp: int
    highlightclock_line_variance: int
    highlightclock_line_verdict: str


class HighlightclockBoard(NamedTuple):
    """All highlights turnaround against deadline lines with the binding row named."""

    highlightclock_lines: tuple[HighlightclockLine, ...]
    highlightclock_binding: str
    highlightclock_overall_bp: int
    highlightclock_total_variance: int


class HighlightclockSummary(NamedTuple):
    """Headline highlights turnaround against deadline summary for operators."""

    highlightclock_summary_verdict: str
    highlightclock_summary_binding: str
    highlightclock_summary_overall_bp: int


def highlightclock_board(rows: Sequence[HighlightclockRow], *,
                   highlightclock_floor_bp: int = 10000) -> HighlightclockBoard:
    """Judge highlights turnaround against deadline row by row against the floor."""
    highlightclock_judged = judge_board(
        tuple((row.highlightclock_row_name, row.highlightclock_row_deadline_minutes,
               row.highlightclock_row_actual_minutes) for row in rows),
        floor_bp=highlightclock_floor_bp,
        verdicts=("highlightclock_early", "highlightclock_late", "highlightclock_ready"),
        prefix="highlightclock", against_plan=True)
    return HighlightclockBoard(
        tuple(HighlightclockLine(*line) for line in highlightclock_judged.judged_lines),
        highlightclock_judged.judged_binding, highlightclock_judged.judged_overall_bp,
        highlightclock_judged.judged_total_diff)


def highlightclock_summary(board: HighlightclockBoard, *,
                   highlightclock_floor_bp: int = 10000) -> HighlightclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return HighlightclockSummary(
        summary_verdict("highlightclock", board.highlightclock_overall_bp,
                        highlightclock_floor_bp),
        board.highlightclock_binding, board.highlightclock_overall_bp)
