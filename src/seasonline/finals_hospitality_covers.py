"""Finals hospitality cover fill by lounge.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CoverfillBoard", "CoverfillLine", "CoverfillRow",
           "CoverfillSummary", "coverfill_board", "coverfill_summary")


class CoverfillRow(NamedTuple):
    """Declared finals hospitality cover fill by lounge facts for one row."""

    coverfill_row_name: str
    coverfill_row_covers: int
    coverfill_row_guests: int


class CoverfillLine(NamedTuple):
    """Judged finals hospitality cover fill by lounge line for one row."""

    coverfill_line_name: str
    coverfill_line_covers: int
    coverfill_line_guests: int
    coverfill_line_rate_bp: int
    coverfill_line_spare: int
    coverfill_line_verdict: str


class CoverfillBoard(NamedTuple):
    """All finals hospitality cover fill by lounge lines with the binding row named."""

    coverfill_lines: tuple[CoverfillLine, ...]
    coverfill_binding: str
    coverfill_overall_bp: int
    coverfill_total_spare: int


class CoverfillSummary(NamedTuple):
    """Headline finals hospitality cover fill by lounge summary for operators."""

    coverfill_summary_verdict: str
    coverfill_summary_binding: str
    coverfill_summary_overall_bp: int


def coverfill_board(rows: Sequence[CoverfillRow], *,
                   coverfill_floor_bp: int = 8000) -> CoverfillBoard:
    """Judge finals hospitality cover fill by lounge row by row against the floor."""
    coverfill_judged = judge_board(
        tuple((row.coverfill_row_name, row.coverfill_row_covers,
               row.coverfill_row_guests) for row in rows),
        floor_bp=coverfill_floor_bp,
        verdicts=("coverfill_empty", "coverfill_quiet", "coverfill_full"),
        prefix="coverfill", binding_by_rate=True)
    return CoverfillBoard(
        tuple(CoverfillLine(*line) for line in coverfill_judged.judged_lines),
        coverfill_judged.judged_binding, coverfill_judged.judged_overall_bp,
        coverfill_judged.judged_total_diff)


def coverfill_summary(board: CoverfillBoard, *,
                   coverfill_floor_bp: int = 8000) -> CoverfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CoverfillSummary(
        summary_verdict("coverfill", board.coverfill_overall_bp,
                        coverfill_floor_bp),
        board.coverfill_binding, board.coverfill_overall_bp)
