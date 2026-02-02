"""Finals volunteer shift fill by team.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("VolunteerfillBoard", "VolunteerfillLine", "VolunteerfillRow",
           "VolunteerfillSummary", "volunteerfill_board", "volunteerfill_summary")


class VolunteerfillRow(NamedTuple):
    """Declared finals volunteer shift fill by team facts for one row."""

    volunteerfill_row_name: str
    volunteerfill_row_shifts: int
    volunteerfill_row_volunteers: int


class VolunteerfillLine(NamedTuple):
    """Judged finals volunteer shift fill by team line for one row."""

    volunteerfill_line_name: str
    volunteerfill_line_shifts: int
    volunteerfill_line_volunteers: int
    volunteerfill_line_rate_bp: int
    volunteerfill_line_spare: int
    volunteerfill_line_verdict: str


class VolunteerfillBoard(NamedTuple):
    """All finals volunteer shift fill by team lines with the binding row named."""

    volunteerfill_lines: tuple[VolunteerfillLine, ...]
    volunteerfill_binding: str
    volunteerfill_overall_bp: int
    volunteerfill_total_spare: int


class VolunteerfillSummary(NamedTuple):
    """Headline finals volunteer shift fill by team summary for operators."""

    volunteerfill_summary_verdict: str
    volunteerfill_summary_binding: str
    volunteerfill_summary_overall_bp: int


def volunteerfill_board(rows: Sequence[VolunteerfillRow], *,
                   volunteerfill_floor_bp: int = 9000) -> VolunteerfillBoard:
    """Judge finals volunteer shift fill by team row by row against the floor."""
    volunteerfill_judged = judge_board(
        tuple((row.volunteerfill_row_name, row.volunteerfill_row_shifts,
               row.volunteerfill_row_volunteers) for row in rows),
        floor_bp=volunteerfill_floor_bp,
        verdicts=("volunteerfill_unmanned", "volunteerfill_thin", "volunteerfill_covered"),
        prefix="volunteerfill", binding_by_rate=True)
    return VolunteerfillBoard(
        tuple(VolunteerfillLine(*line) for line in volunteerfill_judged.judged_lines),
        volunteerfill_judged.judged_binding, volunteerfill_judged.judged_overall_bp,
        volunteerfill_judged.judged_total_diff)


def volunteerfill_summary(board: VolunteerfillBoard, *,
                   volunteerfill_floor_bp: int = 9000) -> VolunteerfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return VolunteerfillSummary(
        summary_verdict("volunteerfill", board.volunteerfill_overall_bp,
                        volunteerfill_floor_bp),
        board.volunteerfill_binding, board.volunteerfill_overall_bp)
