"""Finals programme sales against print run.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ProgrammesellBoard", "ProgrammesellLine", "ProgrammesellRow",
           "ProgrammesellSummary", "programmesell_board", "programmesell_summary")


class ProgrammesellRow(NamedTuple):
    """Declared finals programme sales against print run facts for one row."""

    programmesell_row_name: str
    programmesell_row_printed: int
    programmesell_row_sold: int


class ProgrammesellLine(NamedTuple):
    """Judged finals programme sales against print run line for one row."""

    programmesell_line_name: str
    programmesell_line_printed: int
    programmesell_line_sold: int
    programmesell_line_rate_bp: int
    programmesell_line_spare: int
    programmesell_line_verdict: str


class ProgrammesellBoard(NamedTuple):
    """All finals programme sales against print run lines with the binding row named."""

    programmesell_lines: tuple[ProgrammesellLine, ...]
    programmesell_binding: str
    programmesell_overall_bp: int
    programmesell_total_spare: int


class ProgrammesellSummary(NamedTuple):
    """Headline finals programme sales against print run summary for operators."""

    programmesell_summary_verdict: str
    programmesell_summary_binding: str
    programmesell_summary_overall_bp: int


def programmesell_board(rows: Sequence[ProgrammesellRow], *,
                   programmesell_floor_bp: int = 8500) -> ProgrammesellBoard:
    """Judge finals programme sales against print run row by row against the floor."""
    programmesell_judged = judge_board(
        tuple((row.programmesell_row_name, row.programmesell_row_printed,
               row.programmesell_row_sold) for row in rows),
        floor_bp=programmesell_floor_bp,
        verdicts=("programmesell_unsold", "programmesell_slow", "programmesell_selling"),
        prefix="programmesell", binding_by_rate=True)
    return ProgrammesellBoard(
        tuple(ProgrammesellLine(*line) for line in programmesell_judged.judged_lines),
        programmesell_judged.judged_binding, programmesell_judged.judged_overall_bp,
        programmesell_judged.judged_total_diff)


def programmesell_summary(board: ProgrammesellBoard, *,
                   programmesell_floor_bp: int = 8500) -> ProgrammesellSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ProgrammesellSummary(
        summary_verdict("programmesell", board.programmesell_overall_bp,
                        programmesell_floor_bp),
        board.programmesell_binding, board.programmesell_overall_bp)
