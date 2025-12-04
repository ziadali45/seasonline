"""Manager tenure against contract plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("TenureclockBoard", "TenureclockLine", "TenureclockRow", "TenureclockSummary",
           "tenureclock_board", "tenureclock_summary")


class TenureclockRow(NamedTuple):
    """Declared manager tenure against contract plan facts for one row."""

    tenureclock_row_name: str
    tenureclock_row_contract_months: int
    tenureclock_row_served_months: int


class TenureclockLine(NamedTuple):
    """Judged manager tenure against contract plan line for one row."""

    tenureclock_line_name: str
    tenureclock_line_contract_months: int
    tenureclock_line_served_months: int
    tenureclock_line_rate_bp: int
    tenureclock_line_variance: int
    tenureclock_line_verdict: str


class TenureclockBoard(NamedTuple):
    """All manager tenure against contract plan lines with the binding row named."""

    tenureclock_lines: tuple[TenureclockLine, ...]
    tenureclock_binding: str
    tenureclock_overall_bp: int
    tenureclock_total_variance: int


class TenureclockSummary(NamedTuple):
    """Headline manager tenure against contract plan summary for operators."""

    tenureclock_summary_verdict: str
    tenureclock_summary_binding: str
    tenureclock_summary_overall_bp: int


def tenureclock_board(rows: Sequence[TenureclockRow], *,
                   tenureclock_floor_bp: int = 10000) -> TenureclockBoard:
    """Judge manager tenure against contract plan row by row against the floor."""
    refuse_empty(rows, "tenureclock_no_rows", "no tenureclock rows declared")
    refuse_range(tenureclock_floor_bp, 0, 10000, "tenureclock_floor_range",
                 "tenureclock floor", " basis points")
    judged: list[TenureclockLine] = []
    for row in rows:
        refuse_negative("tenureclock_count_negative",
                        f"tenureclock row {row.tenureclock_row_name!r}",
                        row.tenureclock_row_contract_months, row.tenureclock_row_served_months)
        tenureclock_rate = basis_points_of(row.tenureclock_row_served_months,
                                        row.tenureclock_row_contract_months)
        tenureclock_diff = (row.tenureclock_row_served_months
                         - row.tenureclock_row_contract_months)
        tenureclock_verdict = (
            "tenureclock_early_exit" if tenureclock_diff < 0
            else "tenureclock_overrun" if tenureclock_diff > 0
            else "tenureclock_completed")
        judged.append(TenureclockLine(row.tenureclock_row_name,
                                row.tenureclock_row_contract_months,
                                row.tenureclock_row_served_months, tenureclock_rate,
                                tenureclock_diff, tenureclock_verdict))
    tenureclock_binding_line = max(
        judged, key=lambda line: line.tenureclock_line_variance)
    tenureclock_overall = basis_points_of(
        sum(row.tenureclock_row_served_months for row in rows),
        sum(row.tenureclock_row_contract_months for row in rows))
    return TenureclockBoard(tuple(judged),
                       tenureclock_binding_line.tenureclock_line_name,
                       tenureclock_overall,
                       sum(line.tenureclock_line_variance for line in judged))


def tenureclock_summary(board: TenureclockBoard) -> TenureclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    tenureclock_headline = ("tenureclock_summary_strong"
                         if board.tenureclock_overall_bp >= 10000
                         else "tenureclock_summary_watch")
    return TenureclockSummary(tenureclock_headline, board.tenureclock_binding,
                        board.tenureclock_overall_bp)
