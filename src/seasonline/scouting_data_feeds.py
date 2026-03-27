"""Scouting data feed availability against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ScoutfeedBoard", "ScoutfeedLine", "ScoutfeedRow",
           "ScoutfeedSummary", "scoutfeed_board", "scoutfeed_summary")


class ScoutfeedRow(NamedTuple):
    """Declared scouting data feed availability against plan facts for one row."""

    scoutfeed_row_name: str
    scoutfeed_row_planned_feeds: int
    scoutfeed_row_working_feeds: int


class ScoutfeedLine(NamedTuple):
    """Judged scouting data feed availability against plan line for one row."""

    scoutfeed_line_name: str
    scoutfeed_line_planned_feeds: int
    scoutfeed_line_working_feeds: int
    scoutfeed_line_rate_bp: int
    scoutfeed_line_variance: int
    scoutfeed_line_verdict: str


class ScoutfeedBoard(NamedTuple):
    """All scouting data feed availability against plan lines with the binding row named."""

    scoutfeed_lines: tuple[ScoutfeedLine, ...]
    scoutfeed_binding: str
    scoutfeed_overall_bp: int
    scoutfeed_total_variance: int


class ScoutfeedSummary(NamedTuple):
    """Headline scouting data feed availability against plan summary for operators."""

    scoutfeed_summary_verdict: str
    scoutfeed_summary_binding: str
    scoutfeed_summary_overall_bp: int


def scoutfeed_board(rows: Sequence[ScoutfeedRow], *,
                   scoutfeed_floor_bp: int = 10000) -> ScoutfeedBoard:
    """Judge scouting data feed availability against plan row by row against the floor."""
    scoutfeed_judged = judge_board(
        tuple((row.scoutfeed_row_name, row.scoutfeed_row_planned_feeds,
               row.scoutfeed_row_working_feeds) for row in rows),
        floor_bp=scoutfeed_floor_bp,
        verdicts=("scoutfeed_dark", "scoutfeed_thin", "scoutfeed_live"),
        prefix="scoutfeed", against_plan=True)
    return ScoutfeedBoard(
        tuple(ScoutfeedLine(*line) for line in scoutfeed_judged.judged_lines),
        scoutfeed_judged.judged_binding, scoutfeed_judged.judged_overall_bp,
        scoutfeed_judged.judged_total_diff)


def scoutfeed_summary(board: ScoutfeedBoard, *,
                   scoutfeed_floor_bp: int = 10000) -> ScoutfeedSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ScoutfeedSummary(
        summary_verdict("scoutfeed", board.scoutfeed_overall_bp,
                        scoutfeed_floor_bp),
        board.scoutfeed_binding, board.scoutfeed_overall_bp)
