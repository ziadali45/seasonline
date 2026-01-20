"""Finals broadcast compound space fit.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CompoundfitBoard", "CompoundfitLine", "CompoundfitRow",
           "CompoundfitSummary", "compoundfit_board", "compoundfit_summary")


class CompoundfitRow(NamedTuple):
    """Declared finals broadcast compound space fit facts for one row."""

    compoundfit_row_name: str
    compoundfit_row_slots: int
    compoundfit_row_occupied: int


class CompoundfitLine(NamedTuple):
    """Judged finals broadcast compound space fit line for one row."""

    compoundfit_line_name: str
    compoundfit_line_slots: int
    compoundfit_line_occupied: int
    compoundfit_line_rate_bp: int
    compoundfit_line_spare: int
    compoundfit_line_verdict: str


class CompoundfitBoard(NamedTuple):
    """All finals broadcast compound space fit lines with the binding row named."""

    compoundfit_lines: tuple[CompoundfitLine, ...]
    compoundfit_binding: str
    compoundfit_overall_bp: int
    compoundfit_total_spare: int


class CompoundfitSummary(NamedTuple):
    """Headline finals broadcast compound space fit summary for operators."""

    compoundfit_summary_verdict: str
    compoundfit_summary_binding: str
    compoundfit_summary_overall_bp: int


def compoundfit_board(rows: Sequence[CompoundfitRow], *,
                   compoundfit_floor_bp: int = 8500) -> CompoundfitBoard:
    """Judge finals broadcast compound space fit row by row against the floor."""
    compoundfit_judged = judge_board(
        tuple((row.compoundfit_row_name, row.compoundfit_row_slots,
               row.compoundfit_row_occupied) for row in rows),
        floor_bp=compoundfit_floor_bp,
        verdicts=("compoundfit_empty", "compoundfit_cramped", "compoundfit_fitted"),
        prefix="compoundfit", binding_by_rate=True)
    return CompoundfitBoard(
        tuple(CompoundfitLine(*line) for line in compoundfit_judged.judged_lines),
        compoundfit_judged.judged_binding, compoundfit_judged.judged_overall_bp,
        compoundfit_judged.judged_total_diff)


def compoundfit_summary(board: CompoundfitBoard, *,
                   compoundfit_floor_bp: int = 8500) -> CompoundfitSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CompoundfitSummary(
        summary_verdict("compoundfit", board.compoundfit_overall_bp,
                        compoundfit_floor_bp),
        board.compoundfit_binding, board.compoundfit_overall_bp)
