"""Utility cost against budget by site.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("UtilitycoverBoard", "UtilitycoverLine", "UtilitycoverRow",
           "UtilitycoverSummary", "utilitycover_board", "utilitycover_summary")


class UtilitycoverRow(NamedTuple):
    """Declared utility cost against budget by site facts for one row."""

    utilitycover_row_name: str
    utilitycover_row_budget_cents: int
    utilitycover_row_spent_cents: int


class UtilitycoverLine(NamedTuple):
    """Judged utility cost against budget by site line for one row."""

    utilitycover_line_name: str
    utilitycover_line_budget_cents: int
    utilitycover_line_spent_cents: int
    utilitycover_line_rate_bp: int
    utilitycover_line_gap_cents: int
    utilitycover_line_verdict: str


class UtilitycoverBoard(NamedTuple):
    """All utility cost against budget by site lines with the binding row named."""

    utilitycover_lines: tuple[UtilitycoverLine, ...]
    utilitycover_binding: str
    utilitycover_overall_bp: int
    utilitycover_total_gap_cents: int


class UtilitycoverSummary(NamedTuple):
    """Headline utility cost against budget by site summary for operators."""

    utilitycover_summary_verdict: str
    utilitycover_summary_binding: str
    utilitycover_summary_overall_bp: int


def utilitycover_board(rows: Sequence[UtilitycoverRow], *,
                   utilitycover_floor_bp: int = 9000) -> UtilitycoverBoard:
    """Judge utility cost against budget by site row by row against the floor."""
    refuse_empty(rows, "utilitycover_no_rows", "no utilitycover rows declared")
    refuse_range(utilitycover_floor_bp, 0, 10000, "utilitycover_floor_range",
                 "utilitycover floor", " basis points")
    judged: list[UtilitycoverLine] = []
    for row in rows:
        refuse_negative("utilitycover_count_negative",
                        f"utilitycover row {row.utilitycover_row_name!r}",
                        row.utilitycover_row_budget_cents, row.utilitycover_row_spent_cents)
        utilitycover_rate = basis_points_of(row.utilitycover_row_spent_cents,
                                        row.utilitycover_row_budget_cents)
        utilitycover_diff = (row.utilitycover_row_budget_cents
                         - row.utilitycover_row_spent_cents)
        utilitycover_verdict = (
            "utilitycover_unmetered" if not row.utilitycover_row_budget_cents
            else "utilitycover_over" if utilitycover_rate < utilitycover_floor_bp
            else "utilitycover_within")
        judged.append(UtilitycoverLine(row.utilitycover_row_name,
                                row.utilitycover_row_budget_cents,
                                row.utilitycover_row_spent_cents, utilitycover_rate,
                                utilitycover_diff, utilitycover_verdict))
    utilitycover_binding_line = max(
        judged, key=lambda line: line.utilitycover_line_gap_cents)
    utilitycover_overall = basis_points_of(
        sum(row.utilitycover_row_spent_cents for row in rows),
        sum(row.utilitycover_row_budget_cents for row in rows))
    return UtilitycoverBoard(tuple(judged),
                       utilitycover_binding_line.utilitycover_line_name,
                       utilitycover_overall,
                       sum(line.utilitycover_line_gap_cents for line in judged))


def utilitycover_summary(board: UtilitycoverBoard) -> UtilitycoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    utilitycover_headline = ("utilitycover_summary_strong"
                         if board.utilitycover_overall_bp >= 9000
                         else "utilitycover_summary_watch")
    return UtilitycoverSummary(utilitycover_headline, board.utilitycover_binding,
                        board.utilitycover_overall_bp)
