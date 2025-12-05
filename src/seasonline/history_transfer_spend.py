"""Historical transfer spend against budget.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SpendcoverBoard", "SpendcoverLine", "SpendcoverRow", "SpendcoverSummary",
           "spendcover_board", "spendcover_summary")


class SpendcoverRow(NamedTuple):
    """Declared historical transfer spend against budget facts for one row."""

    spendcover_row_name: str
    spendcover_row_budget_cents: int
    spendcover_row_spent_cents: int


class SpendcoverLine(NamedTuple):
    """Judged historical transfer spend against budget line for one row."""

    spendcover_line_name: str
    spendcover_line_budget_cents: int
    spendcover_line_spent_cents: int
    spendcover_line_rate_bp: int
    spendcover_line_gap_cents: int
    spendcover_line_verdict: str


class SpendcoverBoard(NamedTuple):
    """All historical transfer spend against budget lines with the binding row named."""

    spendcover_lines: tuple[SpendcoverLine, ...]
    spendcover_binding: str
    spendcover_overall_bp: int
    spendcover_total_gap_cents: int


class SpendcoverSummary(NamedTuple):
    """Headline historical transfer spend against budget summary for operators."""

    spendcover_summary_verdict: str
    spendcover_summary_binding: str
    spendcover_summary_overall_bp: int


def spendcover_board(rows: Sequence[SpendcoverRow], *,
                   spendcover_floor_bp: int = 9000) -> SpendcoverBoard:
    """Judge historical transfer spend against budget row by row against the floor."""
    refuse_empty(rows, "spendcover_no_rows", "no spendcover rows declared")
    refuse_range(spendcover_floor_bp, 0, 10000, "spendcover_floor_range",
                 "spendcover floor", " basis points")
    judged: list[SpendcoverLine] = []
    for row in rows:
        refuse_negative("spendcover_count_negative",
                        f"spendcover row {row.spendcover_row_name!r}",
                        row.spendcover_row_budget_cents, row.spendcover_row_spent_cents)
        spendcover_rate = basis_points_of(row.spendcover_row_spent_cents,
                                        row.spendcover_row_budget_cents)
        spendcover_diff = (row.spendcover_row_budget_cents
                         - row.spendcover_row_spent_cents)
        spendcover_verdict = (
            "spendcover_unspent" if not row.spendcover_row_budget_cents
            else "spendcover_cautious" if spendcover_rate < spendcover_floor_bp
            else "spendcover_committed")
        judged.append(SpendcoverLine(row.spendcover_row_name,
                                row.spendcover_row_budget_cents,
                                row.spendcover_row_spent_cents, spendcover_rate,
                                spendcover_diff, spendcover_verdict))
    spendcover_binding_line = max(
        judged, key=lambda line: line.spendcover_line_gap_cents)
    spendcover_overall = basis_points_of(
        sum(row.spendcover_row_spent_cents for row in rows),
        sum(row.spendcover_row_budget_cents for row in rows))
    return SpendcoverBoard(tuple(judged),
                       spendcover_binding_line.spendcover_line_name,
                       spendcover_overall,
                       sum(line.spendcover_line_gap_cents for line in judged))


def spendcover_summary(board: SpendcoverBoard) -> SpendcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    spendcover_headline = ("spendcover_summary_strong"
                         if board.spendcover_overall_bp >= 9000
                         else "spendcover_summary_watch")
    return SpendcoverSummary(spendcover_headline, board.spendcover_binding,
                        board.spendcover_overall_bp)
