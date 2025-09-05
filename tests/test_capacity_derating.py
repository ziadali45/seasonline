"""Capacity derating board."""

from seasonline.capacity_derating import DeratingStand, derating_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_derating_totals_and_binding_stand() -> None:
    board = derating_board([
        DeratingStand("North", 4000, 500, "gangway width"),
        DeratingStand("South", 3000, 2000, "barrier condition"),
        DeratingStand("East", 2000, 0, "none"),
    ])
    assert board.derate_nominal_total == 9000
    assert board.derate_lost_total == 800
    assert board.derate_safe_total == 8200
    assert board.derate_safe_share_bp == 9111
    assert board.derate_lines[0].derate_line_stand == "South"
    assert board.derate_lines[0].derate_line_safe == 2400


def test_derating_refusals() -> None:
    assert_refusals([
        ("derating_no_stands", lambda: derating_board([])),
        ("derating_bp_out_of_range",
         lambda: derating_board([DeratingStand('North', 100, 10001, 'x')])),
        ("derating_count_negative", lambda: derating_board([DeratingStand('North', -1, 0, 'x')])),
    ], InputError)
