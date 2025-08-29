"""Kit supply board."""

from seasonline.errors import InputError
from seasonline.kit_supply import KitSize, kit_board
from tests.factories import assert_refusals


def test_kit_shortfall_per_size() -> None:
    board = kit_board([
        KitSize("S", 12, 14, 0), KitSize("M", 24, 18, 10),
        KitSize("L", 24, 20, 2), KitSize("XL", 8, 8, 0),
    ])
    by_size = {line.kit_line_size: line for line in board.kit_lines}
    assert by_size["S"].kit_line_verdict == "covered"
    assert by_size["M"].kit_line_shortfall == 6
    assert by_size["M"].kit_line_verdict == "covered_by_order"
    assert by_size["L"].kit_line_verdict == "short"
    assert board.kit_sizes_short == 1


def test_kit_refusals() -> None:
    assert_refusals([
        ("kit_no_sizes", lambda: kit_board([])),
        ("kit_count_negative",
         lambda: kit_board([KitSize("M", -1, 0, 0)])),
    ], InputError)
