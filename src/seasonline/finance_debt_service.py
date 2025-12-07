"""Debt service cover by facility.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("DebtcoverBoard", "DebtcoverLine", "DebtcoverRow", "DebtcoverSummary",
           "debtcover_board", "debtcover_summary")


class DebtcoverRow(NamedTuple):
    """Declared debt service cover by facility facts for one row."""

    debtcover_row_name: str
    debtcover_row_due_cents: int
    debtcover_row_paid_cents: int


class DebtcoverLine(NamedTuple):
    """Judged debt service cover by facility line for one row."""

    debtcover_line_name: str
    debtcover_line_due_cents: int
    debtcover_line_paid_cents: int
    debtcover_line_rate_bp: int
    debtcover_line_gap_cents: int
    debtcover_line_verdict: str


class DebtcoverBoard(NamedTuple):
    """All debt service cover by facility lines with the binding row named."""

    debtcover_lines: tuple[DebtcoverLine, ...]
    debtcover_binding: str
    debtcover_overall_bp: int
    debtcover_total_gap_cents: int


class DebtcoverSummary(NamedTuple):
    """Headline debt service cover by facility summary for operators."""

    debtcover_summary_verdict: str
    debtcover_summary_binding: str
    debtcover_summary_overall_bp: int


def debtcover_board(rows: Sequence[DebtcoverRow], *,
                   debtcover_floor_bp: int = 9000) -> DebtcoverBoard:
    """Judge debt service cover by facility row by row against the floor."""
    refuse_empty(rows, "debtcover_no_rows", "no debtcover rows declared")
    refuse_range(debtcover_floor_bp, 0, 10000, "debtcover_floor_range",
                 "debtcover floor", " basis points")
    judged: list[DebtcoverLine] = []
    for row in rows:
        refuse_negative("debtcover_count_negative",
                        f"debtcover row {row.debtcover_row_name!r}",
                        row.debtcover_row_due_cents, row.debtcover_row_paid_cents)
        debtcover_rate = basis_points_of(row.debtcover_row_paid_cents,
                                        row.debtcover_row_due_cents)
        debtcover_diff = (row.debtcover_row_due_cents
                         - row.debtcover_row_paid_cents)
        debtcover_verdict = (
            "debtcover_unpaid" if not row.debtcover_row_due_cents
            else "debtcover_tight" if debtcover_rate < debtcover_floor_bp
            else "debtcover_serviced")
        judged.append(DebtcoverLine(row.debtcover_row_name,
                                row.debtcover_row_due_cents,
                                row.debtcover_row_paid_cents, debtcover_rate,
                                debtcover_diff, debtcover_verdict))
    debtcover_binding_line = max(
        judged, key=lambda line: line.debtcover_line_gap_cents)
    debtcover_overall = basis_points_of(
        sum(row.debtcover_row_paid_cents for row in rows),
        sum(row.debtcover_row_due_cents for row in rows))
    return DebtcoverBoard(tuple(judged),
                       debtcover_binding_line.debtcover_line_name,
                       debtcover_overall,
                       sum(line.debtcover_line_gap_cents for line in judged))


def debtcover_summary(board: DebtcoverBoard) -> DebtcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    debtcover_headline = ("debtcover_summary_strong"
                         if board.debtcover_overall_bp >= 9000
                         else "debtcover_summary_watch")
    return DebtcoverSummary(debtcover_headline, board.debtcover_binding,
                        board.debtcover_overall_bp)
