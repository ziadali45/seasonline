"""Derby result balance across fixtures.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DerbybalanceBoard", "DerbybalanceLine", "DerbybalanceRow",
           "DerbybalanceSummary", "derbybalance_board", "derbybalance_summary")


class DerbybalanceRow(NamedTuple):
    """Declared derby result balance across fixtures facts for one row."""

    derbybalance_row_name: str
    derbybalance_row_meetings: int
    derbybalance_row_home_wins: int


class DerbybalanceLine(NamedTuple):
    """Judged derby result balance across fixtures line for one row."""

    derbybalance_line_name: str
    derbybalance_line_meetings: int
    derbybalance_line_home_wins: int
    derbybalance_line_rate_bp: int
    derbybalance_line_failed: int
    derbybalance_line_verdict: str


class DerbybalanceBoard(NamedTuple):
    """All derby result balance across fixtures lines with the binding row named."""

    derbybalance_lines: tuple[DerbybalanceLine, ...]
    derbybalance_binding: str
    derbybalance_overall_bp: int
    derbybalance_total_failed: int


class DerbybalanceSummary(NamedTuple):
    """Headline derby result balance across fixtures summary for operators."""

    derbybalance_summary_verdict: str
    derbybalance_summary_binding: str
    derbybalance_summary_overall_bp: int


def derbybalance_board(rows: Sequence[DerbybalanceRow], *,
                   derbybalance_floor_bp: int = 4000) -> DerbybalanceBoard:
    """Judge derby result balance across fixtures row by row against the floor."""
    derbybalance_judged = judge_board(
        tuple((row.derbybalance_row_name, row.derbybalance_row_meetings,
               row.derbybalance_row_home_wins) for row in rows),
        floor_bp=derbybalance_floor_bp,
        verdicts=("derbybalance_unplayed", "derbybalance_one_sided", "derbybalance_even"),
        prefix="derbybalance")
    return DerbybalanceBoard(
        tuple(DerbybalanceLine(*line) for line in derbybalance_judged.judged_lines),
        derbybalance_judged.judged_binding, derbybalance_judged.judged_overall_bp,
        derbybalance_judged.judged_total_diff)


def derbybalance_summary(board: DerbybalanceBoard, *,
                   derbybalance_floor_bp: int = 4000) -> DerbybalanceSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DerbybalanceSummary(
        summary_verdict("derbybalance", board.derbybalance_overall_bp,
                        derbybalance_floor_bp),
        board.derbybalance_binding, board.derbybalance_overall_bp)
