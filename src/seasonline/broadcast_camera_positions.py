"""Broadcast camera position fit by gantry.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "camerafit_no_rows", "no camerafit rows declared")
    refuse_range(camerafit_floor_bp, 0, 10000, "camerafit_floor_range",
                 "camerafit floor", " basis points")
    judged: list[CamerafitLine] = []
    for row in rows:
        refuse_negative("camerafit_count_negative",
                        f"camerafit row {row.camerafit_row_name!r}",
                        row.camerafit_row_positions, row.camerafit_row_cameras)
        camerafit_rate = basis_points_of(row.camerafit_row_cameras,
                                        row.camerafit_row_positions)
        camerafit_diff = (row.camerafit_row_positions
                         - row.camerafit_row_cameras)
        camerafit_verdict = (
            "camerafit_empty" if not row.camerafit_row_positions
            else "camerafit_cramped" if camerafit_rate < camerafit_floor_bp
            else "camerafit_fitted")
        judged.append(CamerafitLine(row.camerafit_row_name,
                                row.camerafit_row_positions,
                                row.camerafit_row_cameras, camerafit_rate,
                                camerafit_diff, camerafit_verdict))
    camerafit_binding_line = max(
        judged, key=lambda line: line.camerafit_line_rate_bp)
    camerafit_overall = basis_points_of(
        sum(row.camerafit_row_cameras for row in rows),
        sum(row.camerafit_row_positions for row in rows))
    return CamerafitBoard(tuple(judged),
                       camerafit_binding_line.camerafit_line_name,
                       camerafit_overall,
                       sum(line.camerafit_line_spare for line in judged))


def camerafit_summary(board: CamerafitBoard) -> CamerafitSummary:
    """Headline verdict: overall rate against the declared floor."""
    camerafit_headline = ("camerafit_summary_strong"
                         if board.camerafit_overall_bp >= 9000
                         else "camerafit_summary_watch")
    return CamerafitSummary(camerafit_headline, board.camerafit_binding,
                        board.camerafit_overall_bp)
