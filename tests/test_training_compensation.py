"""Training compensation board."""

from seasonline.errors import InputError
from seasonline.training_compensation import TrainingYear, compensation_board
from tests.factories import assert_refusals

RATES = {"category-1": 9000000, "category-2": 6000000,
         "category-3": 3000000}


def test_compensation_priced_by_category_year() -> None:
    board = compensation_board([
        TrainingYear(10, "category-3"), TrainingYear(11, "category-3"),
        TrainingYear(12, "category-3"), TrainingYear(13, "category-2"),
        TrainingYear(14, "category-2"), TrainingYear(15, "category-1"),
    ], rates_cents=RATES)
    assert board.comp_years_counted == 4
    assert board.comp_years_excluded == 2
    assert board.comp_total_cents == 24000000
    assert board.comp_by_category == (
        ("category-1", 9000000), ("category-2", 12000000),
        ("category-3", 3000000))


def test_compensation_refusals() -> None:
    assert_refusals([
        ("compensation_no_years",
         lambda: compensation_board([], rates_cents=RATES)),
        ("compensation_no_rates",
         lambda: compensation_board([TrainingYear(12, "category-1")],
                                    rates_cents={})),
        ("compensation_category_unknown",
         lambda: compensation_board([TrainingYear(12, "category-9")],
                                    rates_cents=RATES)),
    ], InputError)
