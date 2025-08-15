"""Egress flow board."""

from seasonline.egress_flow import StandFact, egress_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_egress_binding_stand_and_verdicts() -> None:
    board = egress_board([
        StandFact("North", 4000, 4, 200),
        StandFact("South", 3000, 2, 150),
        StandFact("East", 500, 0, 0),
    ], max_minutes=8)
    by_stand = {line.egress_line_stand: line for line in board.egress_lines}
    assert by_stand["North"].egress_line_minutes_bp == 50000
    assert by_stand["North"].egress_line_verdict == "within_limit"
    assert by_stand["South"].egress_line_minutes_bp == 100000
    assert by_stand["South"].egress_line_verdict == "over_limit"
    assert by_stand["East"].egress_line_verdict == "no_exit_flow"
    assert board.egress_binding_stand == "South"
    assert board.egress_over_limit == 2


def test_egress_refusals() -> None:
    assert_refusals([
        ("egress_no_stands", lambda: egress_board([])),
        ("egress_limit_not_positive",
         lambda: egress_board([StandFact('North', 1, 1, 1)], max_minutes=0)),
        ("egress_count_negative", lambda: egress_board([StandFact('North', -1, 1, 1)])),
    ], InputError)
