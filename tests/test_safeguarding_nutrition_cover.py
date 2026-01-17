"""Youth nutrition support cover by squad board."""

from seasonline.safeguarding_nutrition_cover import (
    NutritioncoverRow,
    nutritioncover_board,
    nutritioncover_summary,
)
from tests.factories import refusal_batch


def test_nutritioncover_rates_binding_and_summary() -> None:
    board = nutritioncover_board((
        NutritioncoverRow("under sixteen", 60, 57),
        NutritioncoverRow("under eighteen", 55, 46),
        NutritioncoverRow("under twenty one", 40, 39),
    ))
    assert [line.nutritioncover_line_rate_bp
            for line in board.nutritioncover_lines] == [9500, 8363, 9750]
    assert [line.nutritioncover_line_verdict
            for line in board.nutritioncover_lines] == [
        'nutritioncover_supported',
        'nutritioncover_thin',
        'nutritioncover_supported']
    assert board.nutritioncover_binding == "under twenty one"
    assert board.nutritioncover_overall_bp == 9161
    assert board.nutritioncover_total_spare == 13
    summary = nutritioncover_summary(board)
    assert summary.nutritioncover_summary_verdict == "nutritioncover_summary_strong"
    assert summary.nutritioncover_summary_binding == "under twenty one"
    assert summary.nutritioncover_summary_overall_bp == 9161


def test_nutritioncover_refusals() -> None:
    with refusal_batch("nutritioncover_refusals") as case:
        case("nutritioncover_no_rows", lambda: nutritioncover_board(()))
        case("nutritioncover_count_negative",
             lambda: nutritioncover_board((NutritioncoverRow("probe", -1, 0),)))
        case("nutritioncover_floor_range",
             lambda: nutritioncover_board((NutritioncoverRow("probe", 10, 5),),
                                    nutritioncover_floor_bp=10001))
