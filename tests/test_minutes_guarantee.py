"""Minutes guarantee board."""

from seasonline.errors import InputError
from seasonline.minutes_guarantee import GuaranteePlayer, guarantee_board
from tests.factories import assert_refusals


def test_guarantee_prorated_shortfalls() -> None:
    board = guarantee_board([
        GuaranteePlayer("Alex", 1800, 700, 0),
        GuaranteePlayer("Ben", 1800, 950, 0),
        GuaranteePlayer("Cal", 1800, 500, 10),
    ], season_elapsed_bp=5000)
    by_name = {line.guarantee_line_player: line
               for line in board.guarantee_lines}
    assert by_name["Alex"].guarantee_line_due_by_now == 900
    assert by_name["Alex"].guarantee_line_shortfall == 200
    assert by_name["Alex"].guarantee_line_verdict == "behind_schedule"
    assert by_name["Ben"].guarantee_line_verdict == "ahead"
    assert by_name["Cal"].guarantee_line_due_by_now == 540
    assert by_name["Cal"].guarantee_line_shortfall == 40
    assert board.guarantee_behind == 2


def test_guarantee_refusals() -> None:
    assert_refusals([
        ("guarantee_no_players",
         lambda: guarantee_board([], season_elapsed_bp=5000)),
        ("guarantee_elapsed_out_of_range",
         lambda: guarantee_board([GuaranteePlayer("Alex", 1, 0, 0)],
                                 season_elapsed_bp=10001)),
        ("guarantee_count_negative",
         lambda: guarantee_board([GuaranteePlayer("Alex", -1, 0, 0)],
                                 season_elapsed_bp=5000)),
    ], InputError)
