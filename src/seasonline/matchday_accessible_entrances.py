"""Accessible entrance openings against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AccessgateBoard", "AccessgateLine", "AccessgateRow",
           "AccessgateSummary", "accessgate_board", "accessgate_summary")


class AccessgateRow(NamedTuple):
    """Declared accessible entrance openings against plan facts for one row."""

    accessgate_row_name: str
    accessgate_row_planned_entrances: int
    accessgate_row_opened_entrances: int


class AccessgateLine(NamedTuple):
    """Judged accessible entrance openings against plan line for one row."""

    accessgate_line_name: str
    accessgate_line_planned_entrances: int
    accessgate_line_opened_entrances: int
    accessgate_line_rate_bp: int
    accessgate_line_variance: int
    accessgate_line_verdict: str


class AccessgateBoard(NamedTuple):
    """All accessible entrance openings against plan lines with the binding row named."""

    accessgate_lines: tuple[AccessgateLine, ...]
    accessgate_binding: str
    accessgate_overall_bp: int
    accessgate_total_variance: int


class AccessgateSummary(NamedTuple):
    """Headline accessible entrance openings against plan summary for operators."""

    accessgate_summary_verdict: str
    accessgate_summary_binding: str
    accessgate_summary_overall_bp: int


def accessgate_board(rows: Sequence[AccessgateRow], *,
                   accessgate_floor_bp: int = 10000) -> AccessgateBoard:
    """Judge accessible entrance openings against plan row by row against the floor."""
    accessgate_judged = judge_board(
        tuple((row.accessgate_row_name, row.accessgate_row_planned_entrances,
               row.accessgate_row_opened_entrances) for row in rows),
        floor_bp=accessgate_floor_bp,
        verdicts=("accessgate_shut", "accessgate_short", "accessgate_open"),
        prefix="accessgate", against_plan=True)
    return AccessgateBoard(
        tuple(AccessgateLine(*line) for line in accessgate_judged.judged_lines),
        accessgate_judged.judged_binding, accessgate_judged.judged_overall_bp,
        accessgate_judged.judged_total_diff)


def accessgate_summary(board: AccessgateBoard, *,
                   accessgate_floor_bp: int = 10000) -> AccessgateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AccessgateSummary(
        summary_verdict("accessgate", board.accessgate_overall_bp,
                        accessgate_floor_bp),
        board.accessgate_binding, board.accessgate_overall_bp)
