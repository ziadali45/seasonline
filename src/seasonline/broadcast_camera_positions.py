"""Broadcast camera position fit by gantry.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CamerafitBoard", "CamerafitLine", "CamerafitRow",
           "CamerafitSummary", "camerafit_board", "camerafit_summary")


class CamerafitRow(NamedTuple):
    """Declared broadcast camera position fit by gantry facts for one row."""

    camerafit_row_name: str
    camerafit_row_positions: int
    camerafit_row_cameras: int


class CamerafitLine(NamedTuple):
    """Judged broadcast camera position fit by gantry line for one row."""

    camerafit_line_name: str
    camerafit_line_positions: int
    camerafit_line_cameras: int
    camerafit_line_rate_bp: int
    camerafit_line_spare: int
    camerafit_line_verdict: str


class CamerafitBoard(NamedTuple):
    """All broadcast camera position fit by gantry lines with the binding row named."""

    camerafit_lines: tuple[CamerafitLine, ...]
    camerafit_binding: str
    camerafit_overall_bp: int
    camerafit_total_spare: int


class CamerafitSummary(NamedTuple):
    """Headline broadcast camera position fit by gantry summary for operators."""

    camerafit_summary_verdict: str
    camerafit_summary_binding: str
    camerafit_summary_overall_bp: int


def camerafit_board(rows: Sequence[CamerafitRow], *,
                   camerafit_floor_bp: int = 9000) -> CamerafitBoard:
    """Judge broadcast camera position fit by gantry row by row against the floor."""
    camerafit_judged = judge_board(
        tuple((row.camerafit_row_name, row.camerafit_row_positions,
               row.camerafit_row_cameras) for row in rows),
        floor_bp=camerafit_floor_bp,
        verdicts=("camerafit_empty", "camerafit_cramped", "camerafit_fitted"),
        prefix="camerafit", binding_by_rate=True)
    return CamerafitBoard(
        tuple(CamerafitLine(*line) for line in camerafit_judged.judged_lines),
        camerafit_judged.judged_binding, camerafit_judged.judged_overall_bp,
        camerafit_judged.judged_total_diff)


def camerafit_summary(board: CamerafitBoard, *,
                   camerafit_floor_bp: int = 9000) -> CamerafitSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CamerafitSummary(
        summary_verdict("camerafit", board.camerafit_overall_bp,
                        camerafit_floor_bp),
        board.camerafit_binding, board.camerafit_overall_bp)
