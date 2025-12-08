"""Academy cost recovery by age group.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("AcademycostBoard", "AcademycostLine", "AcademycostRow", "AcademycostSummary",
           "academycost_board", "academycost_summary")


class AcademycostRow(NamedTuple):
    """Declared academy cost recovery by age group facts for one row."""

    academycost_row_name: str
    academycost_row_cost_cents: int
    academycost_row_recovered_cents: int


class AcademycostLine(NamedTuple):
    """Judged academy cost recovery by age group line for one row."""

    academycost_line_name: str
    academycost_line_cost_cents: int
    academycost_line_recovered_cents: int
    academycost_line_rate_bp: int
    academycost_line_gap_cents: int
    academycost_line_verdict: str


class AcademycostBoard(NamedTuple):
    """All academy cost recovery by age group lines with the binding row named."""

    academycost_lines: tuple[AcademycostLine, ...]
    academycost_binding: str
    academycost_overall_bp: int
    academycost_total_gap_cents: int


class AcademycostSummary(NamedTuple):
    """Headline academy cost recovery by age group summary for operators."""

    academycost_summary_verdict: str
    academycost_summary_binding: str
    academycost_summary_overall_bp: int


def academycost_board(rows: Sequence[AcademycostRow], *,
                   academycost_floor_bp: int = 6000) -> AcademycostBoard:
    """Judge academy cost recovery by age group row by row against the floor."""
    refuse_empty(rows, "academycost_no_rows", "no academycost rows declared")
    refuse_range(academycost_floor_bp, 0, 10000, "academycost_floor_range",
                 "academycost floor", " basis points")
    judged: list[AcademycostLine] = []
    for row in rows:
        refuse_negative("academycost_count_negative",
                        f"academycost row {row.academycost_row_name!r}",
                        row.academycost_row_cost_cents, row.academycost_row_recovered_cents)
        academycost_rate = basis_points_of(row.academycost_row_recovered_cents,
                                        row.academycost_row_cost_cents)
        academycost_diff = (row.academycost_row_cost_cents
                         - row.academycost_row_recovered_cents)
        academycost_verdict = (
            "academycost_unfunded" if not row.academycost_row_cost_cents
            else "academycost_subsidised" if academycost_rate < academycost_floor_bp
            else "academycost_recovering")
        judged.append(AcademycostLine(row.academycost_row_name,
                                row.academycost_row_cost_cents,
                                row.academycost_row_recovered_cents, academycost_rate,
                                academycost_diff, academycost_verdict))
    academycost_binding_line = max(
        judged, key=lambda line: line.academycost_line_gap_cents)
    academycost_overall = basis_points_of(
        sum(row.academycost_row_recovered_cents for row in rows),
        sum(row.academycost_row_cost_cents for row in rows))
    return AcademycostBoard(tuple(judged),
                       academycost_binding_line.academycost_line_name,
                       academycost_overall,
                       sum(line.academycost_line_gap_cents for line in judged))


def academycost_summary(board: AcademycostBoard) -> AcademycostSummary:
    """Headline verdict: overall rate against the declared floor."""
    academycost_headline = ("academycost_summary_strong"
                         if board.academycost_overall_bp >= 6000
                         else "academycost_summary_watch")
    return AcademycostSummary(academycost_headline, board.academycost_binding,
                        board.academycost_overall_bp)
