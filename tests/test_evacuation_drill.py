"""Evacuation drill board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.evacuation_drill import DrillFact, drill_board
from tests.factories import assert_refusals

AS_OF = date(2026, 9, 1)


def test_drill_latest_per_stand_verdicts() -> None:
    board = drill_board([
        DrillFact("North", date(2025, 1, 10), 60000, 8),
        DrillFact("North", date(2026, 8, 1), 65000, 8),
        DrillFact("South", date(2025, 6, 1), 50000, 8),
        DrillFact("East", date(2026, 8, 15), 95000, 8),
    ], as_of=AS_OF)
    by_stand = {line.drill_line_stand: line for line in board.drill_lines}
    assert by_stand["North"].drill_line_days_since == 31
    assert by_stand["North"].drill_line_verdict == "current"
    assert by_stand["South"].drill_line_verdict == "overdue"
    assert by_stand["East"].drill_line_verdict == "slow_clearance"
    assert board.drill_overdue == 1 and board.drill_slow == 1


def test_drill_refusals() -> None:
    assert_refusals([
        ("drill_no_drills", lambda: drill_board([], as_of=AS_OF)),
        ("drill_clearance_negative",
         lambda: drill_board([DrillFact('North', AS_OF, -1, 8)], as_of=AS_OF)),
    ], InputError)
