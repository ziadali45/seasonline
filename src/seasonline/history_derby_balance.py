"""Derby result balance across fixtures.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("DerbybalanceBoard", "DerbybalanceLine", "DerbybalanceRow", "DerbybalanceSummary",
           "derbybalance_board", "derbybalance_summary")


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
    refuse_empty(rows, "derbybalance_no_rows", "no derbybalance rows declared")
    refuse_range(derbybalance_floor_bp, 0, 10000, "derbybalance_floor_range",
                 "derbybalance floor", " basis points")
    judged: list[DerbybalanceLine] = []
    for row in rows:
        refuse_negative("derbybalance_count_negative",
                        f"derbybalance row {row.derbybalance_row_name!r}",
                        row.derbybalance_row_meetings, row.derbybalance_row_home_wins)
        derbybalance_rate = basis_points_of(row.derbybalance_row_home_wins,
                                        row.derbybalance_row_meetings)
        derbybalance_diff = (row.derbybalance_row_meetings
                         - row.derbybalance_row_home_wins)
        derbybalance_verdict = (
            "derbybalance_unplayed" if not row.derbybalance_row_meetings
            else "derbybalance_one_sided" if derbybalance_rate < derbybalance_floor_bp
            else "derbybalance_even")
        judged.append(DerbybalanceLine(row.derbybalance_row_name,
                                row.derbybalance_row_meetings,
                                row.derbybalance_row_home_wins, derbybalance_rate,
                                derbybalance_diff, derbybalance_verdict))
    derbybalance_binding_line = max(
        judged, key=lambda line: line.derbybalance_line_failed)
    derbybalance_overall = basis_points_of(
        sum(row.derbybalance_row_home_wins for row in rows),
        sum(row.derbybalance_row_meetings for row in rows))
    return DerbybalanceBoard(tuple(judged),
                       derbybalance_binding_line.derbybalance_line_name,
                       derbybalance_overall,
                       sum(line.derbybalance_line_failed for line in judged))


def derbybalance_summary(board: DerbybalanceBoard) -> DerbybalanceSummary:
    """Headline verdict: overall rate against the declared floor."""
    derbybalance_headline = ("derbybalance_summary_strong"
                         if board.derbybalance_overall_bp >= 4000
                         else "derbybalance_summary_watch")
    return DerbybalanceSummary(derbybalance_headline, board.derbybalance_binding,
                        board.derbybalance_overall_bp)
