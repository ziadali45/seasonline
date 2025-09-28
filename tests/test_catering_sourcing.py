"""Catering sourcing board."""

from seasonline.catering_sourcing import CateringSpend, catering_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_catering_sourcing_shares_exact() -> None:
    board = catering_board([
        CateringSpend("hospitality dining", 1000000, 600000, 700000,
                      300000),
        CateringSpend("concourse kiosks", 2000000, 500000, 400000,
                      700000),
        CateringSpend("staff canteen", 500000, 300000, 350000, 100000),
    ])
    by_category = {line.catering_line_category: line
                   for line in board.catering_lines}
    dining = by_category["hospitality dining"]
    assert dining.catering_line_local_bp == 6000
    assert dining.catering_line_seasonal_bp == 7000
    assert dining.catering_line_plant_based_bp == 3000
    assert dining.catering_line_verdict == "sourcing_met"
    kiosks = by_category["concourse kiosks"]
    assert kiosks.catering_line_local_bp == 2500
    assert kiosks.catering_line_verdict == "local_below_floor"
    canteen = by_category["staff canteen"]
    assert canteen.catering_line_plant_based_bp == 2000
    assert canteen.catering_line_verdict == "plant_based_below_floor"
    assert board.catering_categories_below_floor == 2
    assert board.catering_local_bp == 4000
    assert board.catering_plant_based_bp == 3142


def test_catering_floors_declared() -> None:
    board = catering_board(
        [CateringSpend("kiosks", 100000, 30000, 0, 30000)],
        min_local_bp=2500)
    assert board.catering_lines[0].catering_line_verdict == "sourcing_met"
    assert board.catering_categories_below_floor == 0


def test_catering_refusals() -> None:
    assert_refusals([
        ("catering_no_categories", lambda: catering_board([])),
        ("catering_spend_negative",
         lambda: catering_board([CateringSpend("kiosks", -1, 0, 0, 0)])),
    ], InputError)
