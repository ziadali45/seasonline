"""Commercial yield board."""

from seasonline.commercial_yield import YieldClass, yield_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_yield_per_unit_ranking() -> None:
    board = yield_board([
        YieldClass("pitch boards", 2000000, 100, 80),
        YieldClass("club seats", 5000000, 500, 400),
        YieldClass("programme ads", 300000, 20, 0),
    ])
    by_class = {line.yield_line_class: line for line in board.yield_lines}
    assert by_class["pitch boards"].yield_line_per_sold_cents == 25000
    assert by_class["pitch boards"].yield_line_per_available_cents == 20000
    assert by_class["club seats"].yield_line_per_available_cents == 10000
    assert by_class["programme ads"].yield_line_verdict == "unsold"
    assert board.yield_best_class == "pitch boards"


def test_yield_refusals() -> None:
    assert_refusals([
        ("yield_no_classes", lambda: yield_board([])),
        ("yield_count_negative",
         lambda: yield_board([YieldClass("boards", -1, 1, 1)])),
    ], InputError)
