"""Player nutrition plan reviews against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("NutritionplanBoard", "NutritionplanLine", "NutritionplanRow",
           "NutritionplanSummary", "nutritionplan_board", "nutritionplan_summary")


class NutritionplanRow(NamedTuple):
    """Declared player nutrition plan reviews against plan facts for one row."""

    nutritionplan_row_name: str
    nutritionplan_row_planned_reviews: int
    nutritionplan_row_held_reviews: int


class NutritionplanLine(NamedTuple):
    """Judged player nutrition plan reviews against plan line for one row."""

    nutritionplan_line_name: str
    nutritionplan_line_planned_reviews: int
    nutritionplan_line_held_reviews: int
    nutritionplan_line_rate_bp: int
    nutritionplan_line_variance: int
    nutritionplan_line_verdict: str


class NutritionplanBoard(NamedTuple):
    """All player nutrition plan reviews against plan lines with the binding row named."""

    nutritionplan_lines: tuple[NutritionplanLine, ...]
    nutritionplan_binding: str
    nutritionplan_overall_bp: int
    nutritionplan_total_variance: int


class NutritionplanSummary(NamedTuple):
    """Headline player nutrition plan reviews against plan summary for operators."""

    nutritionplan_summary_verdict: str
    nutritionplan_summary_binding: str
    nutritionplan_summary_overall_bp: int


def nutritionplan_board(rows: Sequence[NutritionplanRow], *,
                   nutritionplan_floor_bp: int = 10000) -> NutritionplanBoard:
    """Judge player nutrition plan reviews against plan row by row against the floor."""
    nutritionplan_judged = judge_board(
        tuple((row.nutritionplan_row_name, row.nutritionplan_row_planned_reviews,
               row.nutritionplan_row_held_reviews) for row in rows),
        floor_bp=nutritionplan_floor_bp,
        verdicts=("nutritionplan_missed", "nutritionplan_partial", "nutritionplan_held"),
        prefix="nutritionplan", against_plan=True)
    return NutritionplanBoard(
        tuple(NutritionplanLine(*line) for line in nutritionplan_judged.judged_lines),
        nutritionplan_judged.judged_binding, nutritionplan_judged.judged_overall_bp,
        nutritionplan_judged.judged_total_diff)


def nutritionplan_summary(board: NutritionplanBoard, *,
                   nutritionplan_floor_bp: int = 10000) -> NutritionplanSummary:
    """Headline verdict: overall rate against the declared floor."""
    return NutritionplanSummary(
        summary_verdict("nutritionplan", board.nutritionplan_overall_bp,
                        nutritionplan_floor_bp),
        board.nutritionplan_binding, board.nutritionplan_overall_bp)
