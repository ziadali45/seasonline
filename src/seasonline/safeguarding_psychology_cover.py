"""Psychology support cover by squad.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PsychcoverBoard", "PsychcoverLine", "PsychcoverRow",
           "PsychcoverSummary", "psychcover_board", "psychcover_summary")


class PsychcoverRow(NamedTuple):
    """Declared psychology support cover by squad facts for one row."""

    psychcover_row_name: str
    psychcover_row_players: int
    psychcover_row_supported: int


class PsychcoverLine(NamedTuple):
    """Judged psychology support cover by squad line for one row."""

    psychcover_line_name: str
    psychcover_line_players: int
    psychcover_line_supported: int
    psychcover_line_rate_bp: int
    psychcover_line_spare: int
    psychcover_line_verdict: str


class PsychcoverBoard(NamedTuple):
    """All psychology support cover by squad lines with the binding row named."""

    psychcover_lines: tuple[PsychcoverLine, ...]
    psychcover_binding: str
    psychcover_overall_bp: int
    psychcover_total_spare: int


class PsychcoverSummary(NamedTuple):
    """Headline psychology support cover by squad summary for operators."""

    psychcover_summary_verdict: str
    psychcover_summary_binding: str
    psychcover_summary_overall_bp: int


def psychcover_board(rows: Sequence[PsychcoverRow], *,
                   psychcover_floor_bp: int = 9000) -> PsychcoverBoard:
    """Judge psychology support cover by squad row by row against the floor."""
    psychcover_judged = judge_board(
        tuple((row.psychcover_row_name, row.psychcover_row_players,
               row.psychcover_row_supported) for row in rows),
        floor_bp=psychcover_floor_bp,
        verdicts=("psychcover_unsupported", "psychcover_thin", "psychcover_supported"),
        prefix="psychcover", binding_by_rate=True)
    return PsychcoverBoard(
        tuple(PsychcoverLine(*line) for line in psychcover_judged.judged_lines),
        psychcover_judged.judged_binding, psychcover_judged.judged_overall_bp,
        psychcover_judged.judged_total_diff)


def psychcover_summary(board: PsychcoverBoard, *,
                   psychcover_floor_bp: int = 9000) -> PsychcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PsychcoverSummary(
        summary_verdict("psychcover", board.psychcover_overall_bp,
                        psychcover_floor_bp),
        board.psychcover_binding, board.psychcover_overall_bp)
