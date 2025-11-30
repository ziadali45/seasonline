"""Finals weather watch readings within limits.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("StormwatchBoard", "StormwatchLine", "StormwatchRow", "StormwatchSummary",
           "stormwatch_board", "stormwatch_summary")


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
    refuse_empty(rows, "stormwatch_no_rows", "no stormwatch rows declared")
    refuse_range(stormwatch_floor_bp, 0, 10000, "stormwatch_floor_range",
                 "stormwatch floor", " basis points")
    judged: list[StormwatchLine] = []
    for row in rows:
        refuse_negative("stormwatch_count_negative",
                        f"stormwatch row {row.stormwatch_row_name!r}",
                        row.stormwatch_row_readings, row.stormwatch_row_in_limit)
        stormwatch_rate = basis_points_of(row.stormwatch_row_in_limit,
                                        row.stormwatch_row_readings)
        stormwatch_diff = (row.stormwatch_row_readings
                         - row.stormwatch_row_in_limit)
        stormwatch_verdict = ("stormwatch_blind" if not row.stormwatch_row_readings
                            else "stormwatch_exposed" if stormwatch_rate < stormwatch_floor_bp
                            else "stormwatch_watched")
        judged.append(StormwatchLine(row.stormwatch_row_name,
                                row.stormwatch_row_readings,
                                row.stormwatch_row_in_limit, stormwatch_rate,
                                stormwatch_diff, stormwatch_verdict))
    stormwatch_binding_line = max(
        judged, key=lambda line: line.stormwatch_line_failed)
    stormwatch_overall = basis_points_of(
        sum(row.stormwatch_row_in_limit for row in rows),
        sum(row.stormwatch_row_readings for row in rows))
    return StormwatchBoard(tuple(judged),
                       stormwatch_binding_line.stormwatch_line_name,
                       stormwatch_overall,
                       sum(line.stormwatch_line_failed for line in judged))


def stormwatch_summary(board: StormwatchBoard) -> StormwatchSummary:
    """Headline verdict: overall rate against the declared floor."""
    stormwatch_headline = ("stormwatch_summary_strong"
                         if board.stormwatch_overall_bp >= 9000
                         else "stormwatch_summary_watch")
    return StormwatchSummary(stormwatch_headline, board.stormwatch_binding,
                        board.stormwatch_overall_bp)
