"""Transfer fee amortisation cover by cohort.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("AmortcoverBoard", "AmortcoverLine", "AmortcoverRow", "AmortcoverSummary",
           "amortcover_board", "amortcover_summary")


class AmortcoverRow(NamedTuple):
    """Declared transfer fee amortisation cover by cohort facts for one row."""

    amortcover_row_name: str
    amortcover_row_fee_cents: int
    amortcover_row_amortised_cents: int


class AmortcoverLine(NamedTuple):
    """Judged transfer fee amortisation cover by cohort line for one row."""

    amortcover_line_name: str
    amortcover_line_fee_cents: int
    amortcover_line_amortised_cents: int
    amortcover_line_rate_bp: int
    amortcover_line_gap_cents: int
    amortcover_line_verdict: str


class AmortcoverBoard(NamedTuple):
    """All transfer fee amortisation cover by cohort lines with the binding row named."""

    amortcover_lines: tuple[AmortcoverLine, ...]
    amortcover_binding: str
    amortcover_overall_bp: int
    amortcover_total_gap_cents: int


class AmortcoverSummary(NamedTuple):
    """Headline transfer fee amortisation cover by cohort summary for operators."""

    amortcover_summary_verdict: str
    amortcover_summary_binding: str
    amortcover_summary_overall_bp: int


def amortcover_board(rows: Sequence[AmortcoverRow], *,
                   amortcover_floor_bp: int = 7500) -> AmortcoverBoard:
    """Judge transfer fee amortisation cover by cohort row by row against the floor."""
    refuse_empty(rows, "amortcover_no_rows", "no amortcover rows declared")
    refuse_range(amortcover_floor_bp, 0, 10000, "amortcover_floor_range",
                 "amortcover floor", " basis points")
    judged: list[AmortcoverLine] = []
    for row in rows:
        refuse_negative("amortcover_count_negative",
                        f"amortcover row {row.amortcover_row_name!r}",
                        row.amortcover_row_fee_cents, row.amortcover_row_amortised_cents)
        amortcover_rate = basis_points_of(row.amortcover_row_amortised_cents,
                                        row.amortcover_row_fee_cents)
        amortcover_diff = (row.amortcover_row_fee_cents
                         - row.amortcover_row_amortised_cents)
        amortcover_verdict = (
            "amortcover_unbooked" if not row.amortcover_row_fee_cents
            else "amortcover_backloaded" if amortcover_rate < amortcover_floor_bp
            else "amortcover_even")
        judged.append(AmortcoverLine(row.amortcover_row_name,
                                row.amortcover_row_fee_cents,
                                row.amortcover_row_amortised_cents, amortcover_rate,
                                amortcover_diff, amortcover_verdict))
    amortcover_binding_line = max(
        judged, key=lambda line: line.amortcover_line_gap_cents)
    amortcover_overall = basis_points_of(
        sum(row.amortcover_row_amortised_cents for row in rows),
        sum(row.amortcover_row_fee_cents for row in rows))
    return AmortcoverBoard(tuple(judged),
                       amortcover_binding_line.amortcover_line_name,
                       amortcover_overall,
                       sum(line.amortcover_line_gap_cents for line in judged))


def amortcover_summary(board: AmortcoverBoard) -> AmortcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    amortcover_headline = ("amortcover_summary_strong"
                         if board.amortcover_overall_bp >= 7500
                         else "amortcover_summary_watch")
    return AmortcoverSummary(amortcover_headline, board.amortcover_binding,
                        board.amortcover_overall_bp)
