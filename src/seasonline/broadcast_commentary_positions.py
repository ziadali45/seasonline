"""Broadcast commentary booth fit by gantry.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("BoothfitBoard", "BoothfitLine", "BoothfitRow",
           "BoothfitSummary", "boothfit_board", "boothfit_summary")


class BoothfitRow(NamedTuple):
    """Declared broadcast commentary booth fit by gantry facts for one row."""

    boothfit_row_name: str
    boothfit_row_booths: int
    boothfit_row_occupied: int


class BoothfitLine(NamedTuple):
    """Judged broadcast commentary booth fit by gantry line for one row."""

    boothfit_line_name: str
    boothfit_line_booths: int
    boothfit_line_occupied: int
    boothfit_line_rate_bp: int
    boothfit_line_spare: int
    boothfit_line_verdict: str


class BoothfitBoard(NamedTuple):
    """All broadcast commentary booth fit by gantry lines with the binding row named."""

    boothfit_lines: tuple[BoothfitLine, ...]
    boothfit_binding: str
    boothfit_overall_bp: int
    boothfit_total_spare: int


class BoothfitSummary(NamedTuple):
    """Headline broadcast commentary booth fit by gantry summary for operators."""

    boothfit_summary_verdict: str
    boothfit_summary_binding: str
    boothfit_summary_overall_bp: int


def boothfit_board(rows: Sequence[BoothfitRow], *,
                   boothfit_floor_bp: int = 9000) -> BoothfitBoard:
    """Judge broadcast commentary booth fit by gantry row by row against the floor."""
    boothfit_judged = judge_board(
        tuple((row.boothfit_row_name, row.boothfit_row_booths,
               row.boothfit_row_occupied) for row in rows),
        floor_bp=boothfit_floor_bp,
        verdicts=("boothfit_empty", "boothfit_cramped", "boothfit_fitted"),
        prefix="boothfit", binding_by_rate=True)
    return BoothfitBoard(
        tuple(BoothfitLine(*line) for line in boothfit_judged.judged_lines),
        boothfit_judged.judged_binding, boothfit_judged.judged_overall_bp,
        boothfit_judged.judged_total_diff)


def boothfit_summary(board: BoothfitBoard, *,
                   boothfit_floor_bp: int = 9000) -> BoothfitSummary:
    """Headline verdict: overall rate against the declared floor."""
    return BoothfitSummary(
        summary_verdict("boothfit", board.boothfit_overall_bp,
                        boothfit_floor_bp),
        board.boothfit_binding, board.boothfit_overall_bp)
