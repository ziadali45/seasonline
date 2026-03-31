"""Player nutrition plan reviews against plan board."""

from seasonline.medical_nutrition_plans import (
    NutritionplanRow,
    nutritionplan_board,
    nutritionplan_summary,
)
from tests.factories import board_refusals


def test_nutritionplan_rates_binding_and_summary() -> None:
    board = nutritionplan_board((
        NutritionplanRow("upper tier", 14, 11),
        NutritionplanRow("lower tier", 20, 22),
        NutritionplanRow("hospitality tier", 14, 14),
    ))
    assert [line.nutritionplan_line_rate_bp
            for line in board.nutritionplan_lines] == [7857, 11000, 10000]
    assert [line.nutritionplan_line_verdict
            for line in board.nutritionplan_lines] == [
        'nutritionplan_missed',
        'nutritionplan_partial',
        'nutritionplan_held']
    assert board.nutritionplan_binding == "lower tier"
    assert board.nutritionplan_overall_bp == 9791
    assert board.nutritionplan_total_variance == -1
    summary = nutritionplan_summary(board)
    assert summary.nutritionplan_summary_verdict == "nutritionplan_summary_watch"
    assert summary.nutritionplan_summary_binding == "lower tier"
    assert summary.nutritionplan_summary_overall_bp == 9791


def test_nutritionplan_refusals() -> None:
    board_refusals("nutritionplan", nutritionplan_board, NutritionplanRow)
