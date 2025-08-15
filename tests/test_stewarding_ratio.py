"""Stewarding ratio board."""

from seasonline.errors import InputError
from seasonline.stewarding_ratio import StewardStand, steward_board
from tests.factories import assert_refusals


def test_steward_shortfalls_and_qualified_share() -> None:
    board = steward_board([
        StewardStand("North", 4000, 20, 10, 250, 4000),
        StewardStand("South", 3000, 8, 2, 250, 4000),
        StewardStand("East", 1000, 10, 1, 250, 4000),
    ])
    by_stand = {line.steward_line_stand: line for line in board.steward_lines}
    assert by_stand["North"].steward_line_needed == 16
    assert by_stand["North"].steward_line_verdict == "staffed"
    assert by_stand["South"].steward_line_needed == 12
    assert by_stand["South"].steward_line_short == 4
    assert by_stand["South"].steward_line_verdict == "short_stewards"
    assert by_stand["East"].steward_line_qualified_bp == 1000
    assert by_stand["East"].steward_line_verdict == "qualified_share_low"
    assert board.steward_total_short == 4
    assert board.steward_action_needed == 2


def test_steward_refusals() -> None:
    assert_refusals([
        ("steward_no_stands", lambda: steward_board([])),
        ("steward_ratio_not_positive",
         lambda: steward_board([StewardStand('North', 100, 1, 1, 0, 0)])),
    ], InputError)
