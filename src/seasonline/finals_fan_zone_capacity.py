"""Finals fan zone capacity by area.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("FanzonefillBoard", "FanzonefillLine", "FanzonefillRow",
           "FanzonefillSummary", "fanzonefill_board", "fanzonefill_summary")


class FanzonefillRow(NamedTuple):
    """Declared finals fan zone capacity by area facts for one row."""

    fanzonefill_row_name: str
    fanzonefill_row_capacity: int
    fanzonefill_row_visitors: int


class FanzonefillLine(NamedTuple):
    """Judged finals fan zone capacity by area line for one row."""

    fanzonefill_line_name: str
    fanzonefill_line_capacity: int
    fanzonefill_line_visitors: int
    fanzonefill_line_rate_bp: int
    fanzonefill_line_spare: int
    fanzonefill_line_verdict: str


class FanzonefillBoard(NamedTuple):
    """All finals fan zone capacity by area lines with the binding row named."""

    fanzonefill_lines: tuple[FanzonefillLine, ...]
    fanzonefill_binding: str
    fanzonefill_overall_bp: int
    fanzonefill_total_spare: int


class FanzonefillSummary(NamedTuple):
    """Headline finals fan zone capacity by area summary for operators."""

    fanzonefill_summary_verdict: str
    fanzonefill_summary_binding: str
    fanzonefill_summary_overall_bp: int


def fanzonefill_board(rows: Sequence[FanzonefillRow], *,
                   fanzonefill_floor_bp: int = 8000) -> FanzonefillBoard:
    """Judge finals fan zone capacity by area row by row against the floor."""
    fanzonefill_judged = judge_board(
        tuple((row.fanzonefill_row_name, row.fanzonefill_row_capacity,
               row.fanzonefill_row_visitors) for row in rows),
        floor_bp=fanzonefill_floor_bp,
        verdicts=("fanzonefill_empty", "fanzonefill_quiet", "fanzonefill_full"),
        prefix="fanzonefill", binding_by_rate=True)
    return FanzonefillBoard(
        tuple(FanzonefillLine(*line) for line in fanzonefill_judged.judged_lines),
        fanzonefill_judged.judged_binding, fanzonefill_judged.judged_overall_bp,
        fanzonefill_judged.judged_total_diff)


def fanzonefill_summary(board: FanzonefillBoard, *,
                   fanzonefill_floor_bp: int = 8000) -> FanzonefillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return FanzonefillSummary(
        summary_verdict("fanzonefill", board.fanzonefill_overall_bp,
                        fanzonefill_floor_bp),
        board.fanzonefill_binding, board.fanzonefill_overall_bp)
