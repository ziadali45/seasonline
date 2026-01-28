"""Youth nutrition support cover by squad.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("NutritioncoverBoard", "NutritioncoverLine", "NutritioncoverRow",
           "NutritioncoverSummary", "nutritioncover_board", "nutritioncover_summary")


class NutritioncoverRow(NamedTuple):
    """Declared youth nutrition support cover by squad facts for one row."""

    nutritioncover_row_name: str
    nutritioncover_row_players: int
    nutritioncover_row_supported: int


class NutritioncoverLine(NamedTuple):
    """Judged youth nutrition support cover by squad line for one row."""

    nutritioncover_line_name: str
    nutritioncover_line_players: int
    nutritioncover_line_supported: int
    nutritioncover_line_rate_bp: int
    nutritioncover_line_spare: int
    nutritioncover_line_verdict: str


class NutritioncoverBoard(NamedTuple):
    """All youth nutrition support cover by squad lines with the binding row named."""

    nutritioncover_lines: tuple[NutritioncoverLine, ...]
    nutritioncover_binding: str
    nutritioncover_overall_bp: int
    nutritioncover_total_spare: int


class NutritioncoverSummary(NamedTuple):
    """Headline youth nutrition support cover by squad summary for operators."""

    nutritioncover_summary_verdict: str
    nutritioncover_summary_binding: str
    nutritioncover_summary_overall_bp: int


def nutritioncover_board(rows: Sequence[NutritioncoverRow], *,
                   nutritioncover_floor_bp: int = 9000) -> NutritioncoverBoard:
    """Judge youth nutrition support cover by squad row by row against the floor."""
    nutritioncover_judged = judge_board(
        tuple((row.nutritioncover_row_name, row.nutritioncover_row_players,
               row.nutritioncover_row_supported) for row in rows),
        floor_bp=nutritioncover_floor_bp,
        verdicts=("nutritioncover_unsupported", "nutritioncover_thin",
                  "nutritioncover_supported"),
        prefix="nutritioncover", binding_by_rate=True)
    return NutritioncoverBoard(
        tuple(NutritioncoverLine(*line) for line in nutritioncover_judged.judged_lines),
        nutritioncover_judged.judged_binding, nutritioncover_judged.judged_overall_bp,
        nutritioncover_judged.judged_total_diff)


def nutritioncover_summary(board: NutritioncoverBoard, *,
                   nutritioncover_floor_bp: int = 9000) -> NutritioncoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return NutritioncoverSummary(
        summary_verdict("nutritioncover", board.nutritioncover_overall_bp,
                        nutritioncover_floor_bp),
        board.nutritioncover_binding, board.nutritioncover_overall_bp)
