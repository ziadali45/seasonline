"""Academy welfare checks board."""

from datetime import date

from seasonline.academy_welfare import WelfarePlayer, welfare_board
from seasonline.errors import InputError
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_welfare_overdue_named_per_player() -> None:
    board = welfare_board([
        WelfarePlayer("Alex", True, date(2026, 10, 20)),
        WelfarePlayer("Ben", True, date(2026, 8, 15)),
        WelfarePlayer("Cal", True, None),
        WelfarePlayer("Dan", False, None),
    ], as_of=AS_OF)
    by_name = {line.welfare_line_player: line for line in board.welfare_lines}
    assert by_name["Alex"].welfare_line_days_since_check == 12
    assert by_name["Alex"].welfare_line_verdict == "current"
    assert by_name["Ben"].welfare_line_days_since_check == 78
    assert by_name["Ben"].welfare_line_verdict == "overdue"
    assert by_name["Cal"].welfare_line_verdict == "never_checked"
    assert by_name["Dan"].welfare_line_verdict == "not_required"
    assert board.welfare_overdue == 2


def test_welfare_refusals() -> None:
    assert_refusals([
        ("welfare_no_players", lambda: welfare_board([], as_of=AS_OF)),
        ("welfare_gap_negative",
         lambda: welfare_board([WelfarePlayer("Alex", True, AS_OF)],
                               as_of=AS_OF, max_gap_days=-1)),
    ], InputError)
