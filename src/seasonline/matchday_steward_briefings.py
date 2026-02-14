"""Steward briefing completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("StewardbriefBoard", "StewardbriefLine", "StewardbriefRow",
           "StewardbriefSummary", "stewardbrief_board", "stewardbrief_summary")


class StewardbriefRow(NamedTuple):
    """Declared steward briefing completion against plan facts for one row."""

    stewardbrief_row_name: str
    stewardbrief_row_planned_briefings: int
    stewardbrief_row_held_briefings: int


class StewardbriefLine(NamedTuple):
    """Judged steward briefing completion against plan line for one row."""

    stewardbrief_line_name: str
    stewardbrief_line_planned_briefings: int
    stewardbrief_line_held_briefings: int
    stewardbrief_line_rate_bp: int
    stewardbrief_line_variance: int
    stewardbrief_line_verdict: str


class StewardbriefBoard(NamedTuple):
    """All steward briefing completion against plan lines with the binding row named."""

    stewardbrief_lines: tuple[StewardbriefLine, ...]
    stewardbrief_binding: str
    stewardbrief_overall_bp: int
    stewardbrief_total_variance: int


class StewardbriefSummary(NamedTuple):
    """Headline steward briefing completion against plan summary for operators."""

    stewardbrief_summary_verdict: str
    stewardbrief_summary_binding: str
    stewardbrief_summary_overall_bp: int


def stewardbrief_board(rows: Sequence[StewardbriefRow], *,
                   stewardbrief_floor_bp: int = 10000) -> StewardbriefBoard:
    """Judge steward briefing completion against plan row by row against the floor."""
    stewardbrief_judged = judge_board(
        tuple((row.stewardbrief_row_name, row.stewardbrief_row_planned_briefings,
               row.stewardbrief_row_held_briefings) for row in rows),
        floor_bp=stewardbrief_floor_bp,
        verdicts=("stewardbrief_missed", "stewardbrief_partial", "stewardbrief_held"),
        prefix="stewardbrief", against_plan=True)
    return StewardbriefBoard(
        tuple(StewardbriefLine(*line) for line in stewardbrief_judged.judged_lines),
        stewardbrief_judged.judged_binding, stewardbrief_judged.judged_overall_bp,
        stewardbrief_judged.judged_total_diff)


def stewardbrief_summary(board: StewardbriefBoard, *,
                   stewardbrief_floor_bp: int = 10000) -> StewardbriefSummary:
    """Headline verdict: overall rate against the declared floor."""
    return StewardbriefSummary(
        summary_verdict("stewardbrief", board.stewardbrief_overall_bp,
                        stewardbrief_floor_bp),
        board.stewardbrief_binding, board.stewardbrief_overall_bp)
