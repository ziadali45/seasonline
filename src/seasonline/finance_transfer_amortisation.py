"""Transfer fee amortisation cover by cohort.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AmortcoverBoard", "AmortcoverLine", "AmortcoverRow",
           "AmortcoverSummary", "amortcover_board", "amortcover_summary")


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
    amortcover_judged = judge_board(
        tuple((row.amortcover_row_name, row.amortcover_row_fee_cents,
               row.amortcover_row_amortised_cents) for row in rows),
        floor_bp=amortcover_floor_bp,
        verdicts=("amortcover_unbooked", "amortcover_backloaded", "amortcover_even"),
        prefix="amortcover")
    return AmortcoverBoard(
        tuple(AmortcoverLine(*line) for line in amortcover_judged.judged_lines),
        amortcover_judged.judged_binding, amortcover_judged.judged_overall_bp,
        amortcover_judged.judged_total_diff)


def amortcover_summary(board: AmortcoverBoard, *,
                   amortcover_floor_bp: int = 7500) -> AmortcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AmortcoverSummary(
        summary_verdict("amortcover", board.amortcover_overall_bp,
                        amortcover_floor_bp),
        board.amortcover_binding, board.amortcover_overall_bp)
