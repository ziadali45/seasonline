"""Finals supporter coach loading by route.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CoachloadBoard", "CoachloadLine", "CoachloadRow",
           "CoachloadSummary", "coachload_board", "coachload_summary")


class CoachloadRow(NamedTuple):
    """Declared finals supporter coach loading by route facts for one row."""

    coachload_row_name: str
    coachload_row_seats: int
    coachload_row_passengers: int


class CoachloadLine(NamedTuple):
    """Judged finals supporter coach loading by route line for one row."""

    coachload_line_name: str
    coachload_line_seats: int
    coachload_line_passengers: int
    coachload_line_rate_bp: int
    coachload_line_spare: int
    coachload_line_verdict: str


class CoachloadBoard(NamedTuple):
    """All finals supporter coach loading by route lines with the binding row named."""

    coachload_lines: tuple[CoachloadLine, ...]
    coachload_binding: str
    coachload_overall_bp: int
    coachload_total_spare: int


class CoachloadSummary(NamedTuple):
    """Headline finals supporter coach loading by route summary for operators."""

    coachload_summary_verdict: str
    coachload_summary_binding: str
    coachload_summary_overall_bp: int


def coachload_board(rows: Sequence[CoachloadRow], *,
                   coachload_floor_bp: int = 8000) -> CoachloadBoard:
    """Judge finals supporter coach loading by route row by row against the floor."""
    coachload_judged = judge_board(
        tuple((row.coachload_row_name, row.coachload_row_seats,
               row.coachload_row_passengers) for row in rows),
        floor_bp=coachload_floor_bp,
        verdicts=("coachload_idle", "coachload_light", "coachload_full"),
        prefix="coachload", binding_by_rate=True)
    return CoachloadBoard(
        tuple(CoachloadLine(*line) for line in coachload_judged.judged_lines),
        coachload_judged.judged_binding, coachload_judged.judged_overall_bp,
        coachload_judged.judged_total_diff)


def coachload_summary(board: CoachloadBoard, *,
                   coachload_floor_bp: int = 8000) -> CoachloadSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CoachloadSummary(
        summary_verdict("coachload", board.coachload_overall_bp,
                        coachload_floor_bp),
        board.coachload_binding, board.coachload_overall_bp)
