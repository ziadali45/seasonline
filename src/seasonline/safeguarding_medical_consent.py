"""Medical consent currency by squad.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ConsentcoverBoard", "ConsentcoverLine", "ConsentcoverRow",
           "ConsentcoverSummary", "consentcover_board", "consentcover_summary")


class ConsentcoverRow(NamedTuple):
    """Declared medical consent currency by squad facts for one row."""

    consentcover_row_name: str
    consentcover_row_players: int
    consentcover_row_consented: int


class ConsentcoverLine(NamedTuple):
    """Judged medical consent currency by squad line for one row."""

    consentcover_line_name: str
    consentcover_line_players: int
    consentcover_line_consented: int
    consentcover_line_rate_bp: int
    consentcover_line_failed: int
    consentcover_line_verdict: str


class ConsentcoverBoard(NamedTuple):
    """All medical consent currency by squad lines with the binding row named."""

    consentcover_lines: tuple[ConsentcoverLine, ...]
    consentcover_binding: str
    consentcover_overall_bp: int
    consentcover_total_failed: int


class ConsentcoverSummary(NamedTuple):
    """Headline medical consent currency by squad summary for operators."""

    consentcover_summary_verdict: str
    consentcover_summary_binding: str
    consentcover_summary_overall_bp: int


def consentcover_board(rows: Sequence[ConsentcoverRow], *,
                   consentcover_floor_bp: int = 9800) -> ConsentcoverBoard:
    """Judge medical consent currency by squad row by row against the floor."""
    consentcover_judged = judge_board(
        tuple((row.consentcover_row_name, row.consentcover_row_players,
               row.consentcover_row_consented) for row in rows),
        floor_bp=consentcover_floor_bp,
        verdicts=("consentcover_missing", "consentcover_expiring", "consentcover_current"),
        prefix="consentcover")
    return ConsentcoverBoard(
        tuple(ConsentcoverLine(*line) for line in consentcover_judged.judged_lines),
        consentcover_judged.judged_binding, consentcover_judged.judged_overall_bp,
        consentcover_judged.judged_total_diff)


def consentcover_summary(board: ConsentcoverBoard, *,
                   consentcover_floor_bp: int = 9800) -> ConsentcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ConsentcoverSummary(
        summary_verdict("consentcover", board.consentcover_overall_bp,
                        consentcover_floor_bp),
        board.consentcover_binding, board.consentcover_overall_bp)
