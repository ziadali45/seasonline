"""Finals weather watch readings within limits.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("StormwatchBoard", "StormwatchLine", "StormwatchRow",
           "StormwatchSummary", "stormwatch_board", "stormwatch_summary")


class StormwatchRow(NamedTuple):
    """Declared finals weather watch readings within limits facts for one row."""

    stormwatch_row_name: str
    stormwatch_row_readings: int
    stormwatch_row_in_limit: int


class StormwatchLine(NamedTuple):
    """Judged finals weather watch readings within limits line for one row."""

    stormwatch_line_name: str
    stormwatch_line_readings: int
    stormwatch_line_in_limit: int
    stormwatch_line_rate_bp: int
    stormwatch_line_failed: int
    stormwatch_line_verdict: str


class StormwatchBoard(NamedTuple):
    """All finals weather watch readings within limits lines with the binding row named."""

    stormwatch_lines: tuple[StormwatchLine, ...]
    stormwatch_binding: str
    stormwatch_overall_bp: int
    stormwatch_total_failed: int


class StormwatchSummary(NamedTuple):
    """Headline finals weather watch readings within limits summary for operators."""

    stormwatch_summary_verdict: str
    stormwatch_summary_binding: str
    stormwatch_summary_overall_bp: int


def stormwatch_board(rows: Sequence[StormwatchRow], *,
                   stormwatch_floor_bp: int = 9000) -> StormwatchBoard:
    """Judge finals weather watch readings within limits row by row against the floor."""
    stormwatch_judged = judge_board(
        tuple((row.stormwatch_row_name, row.stormwatch_row_readings,
               row.stormwatch_row_in_limit) for row in rows),
        floor_bp=stormwatch_floor_bp,
        verdicts=("stormwatch_blind", "stormwatch_exposed", "stormwatch_watched"),
        prefix="stormwatch")
    return StormwatchBoard(
        tuple(StormwatchLine(*line) for line in stormwatch_judged.judged_lines),
        stormwatch_judged.judged_binding, stormwatch_judged.judged_overall_bp,
        stormwatch_judged.judged_total_diff)


def stormwatch_summary(board: StormwatchBoard, *,
                   stormwatch_floor_bp: int = 9000) -> StormwatchSummary:
    """Headline verdict: overall rate against the declared floor."""
    return StormwatchSummary(
        summary_verdict("stormwatch", board.stormwatch_overall_bp,
                        stormwatch_floor_bp),
        board.stormwatch_binding, board.stormwatch_overall_bp)
