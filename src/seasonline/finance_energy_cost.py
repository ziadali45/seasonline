"""Energy cost against budget by site.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("EnergycoverBoard", "EnergycoverLine", "EnergycoverRow",
           "EnergycoverSummary", "energycover_board", "energycover_summary")


class EnergycoverRow(NamedTuple):
    """Declared energy cost against budget by site facts for one row."""

    energycover_row_name: str
    energycover_row_budget_cents: int
    energycover_row_spent_cents: int


class EnergycoverLine(NamedTuple):
    """Judged energy cost against budget by site line for one row."""

    energycover_line_name: str
    energycover_line_budget_cents: int
    energycover_line_spent_cents: int
    energycover_line_rate_bp: int
    energycover_line_gap_cents: int
    energycover_line_verdict: str


class EnergycoverBoard(NamedTuple):
    """All energy cost against budget by site lines with the binding row named."""

    energycover_lines: tuple[EnergycoverLine, ...]
    energycover_binding: str
    energycover_overall_bp: int
    energycover_total_gap_cents: int


class EnergycoverSummary(NamedTuple):
    """Headline energy cost against budget by site summary for operators."""

    energycover_summary_verdict: str
    energycover_summary_binding: str
    energycover_summary_overall_bp: int


def energycover_board(rows: Sequence[EnergycoverRow], *,
                   energycover_floor_bp: int = 9000) -> EnergycoverBoard:
    """Judge energy cost against budget by site row by row against the floor."""
    energycover_judged = judge_board(
        tuple((row.energycover_row_name, row.energycover_row_budget_cents,
               row.energycover_row_spent_cents) for row in rows),
        floor_bp=energycover_floor_bp,
        verdicts=("energycover_unmetered", "energycover_over", "energycover_within"),
        prefix="energycover")
    return EnergycoverBoard(
        tuple(EnergycoverLine(*line) for line in energycover_judged.judged_lines),
        energycover_judged.judged_binding, energycover_judged.judged_overall_bp,
        energycover_judged.judged_total_diff)


def energycover_summary(board: EnergycoverBoard, *,
                   energycover_floor_bp: int = 9000) -> EnergycoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return EnergycoverSummary(
        summary_verdict("energycover", board.energycover_overall_bp,
                        energycover_floor_bp),
        board.energycover_binding, board.energycover_overall_bp)
