"""Return-from-break burden board."""

from seasonline.break_return_load import (
    ReturnPlayer,
    burden_minutes,
    return_board,
)
from seasonline.errors import InputError
from tests.factories import refused


def test_return_burden_formula_and_verdicts() -> None:
    heavy = ReturnPlayer(1, "Alex", 180, 2, 10, 3)
    assert burden_minutes(heavy) == 180 + 60 + 30
    board = return_board((
        heavy,
        ReturnPlayer(2, "Ben", 90, 1, 2, 4),
        ReturnPlayer(3, "Cal", 150, 2, 0, 1),
        ReturnPlayer(4, "Dee", 30, 1, 1, 5),
    ))
    by_id = {line.return_line_player_id: line for line in board.return_board_lines}
    assert by_id[1].return_line_verdict == "rest_recommended"
    assert by_id[2].return_line_burden_minutes == 117
    assert by_id[2].return_line_verdict == "full_training"
    assert by_id[3].return_line_burden_minutes == 180
    assert by_id[3].return_line_verdict == "rest_recommended"  # played yesterday
    assert by_id[4].return_line_verdict == "full_training"
    assert board.return_board_rested == 2 and board.return_board_managed == 0


def test_return_managed_band_and_refusals() -> None:
    board = return_board([ReturnPlayer(1, "Alex", 165, 1, 0, 4)])
    assert board.return_board_lines[0].return_line_verdict == "managed_minutes"
    assert board.return_board_managed == 1
    with refused("return_no_players", InputError):
        return_board([])
    with refused("return_thresholds_inverted", InputError):
        return_board([ReturnPlayer(1, "Alex", 0, 0, 0, 3)],
                     managed_threshold=240, rest_threshold=180)
