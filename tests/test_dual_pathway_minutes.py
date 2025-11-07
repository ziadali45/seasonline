"""Dual pathway combined minutes board."""

from seasonline.dual_pathway_minutes import DualPlayer, dual_board
from seasonline.errors import InputError
from tests.factories import refused


def test_dual_combined_caps() -> None:
    board = dual_board((
        DualPlayer(1, "Alex", 120, 90, 2, 1),
        DualPlayer(2, "Ben", 60, 60, 1, 1),
        DualPlayer(3, "Cal", 0, 90, 0, 1),
        DualPlayer(4, "Dee", 30, 30, 4, 4),
    ), max_combined_minutes=180, max_combined_appearances=6)
    by_id = {line.dual_line_player_id: line for line in board.dual_board_lines}
    assert by_id[1].dual_line_combined_minutes == 210
    assert by_id[1].dual_line_minutes_over == 30
    assert by_id[1].dual_line_verdict == "over_minutes_cap"
    assert by_id[2].dual_line_verdict == "within_caps"
    assert by_id[2].dual_line_senior_share_bp == 5000
    assert by_id[3].dual_line_verdict == "senior_only"
    assert by_id[4].dual_line_verdict == "over_appearances_cap"
    assert board.dual_board_over_cap == 2 and board.dual_board_senior_only == 1
    assert board.dual_board_lines[0].dual_line_player_id == 1


def test_dual_refusals() -> None:
    with refused("dual_no_players", InputError):
        dual_board([], max_combined_minutes=180, max_combined_appearances=6)
    with refused("dual_cap_not_positive", InputError):
        dual_board([DualPlayer(1, "Alex", 0, 0, 0, 0)],
                   max_combined_minutes=0, max_combined_appearances=6)
    with refused("dual_count_negative", InputError):
        dual_board([DualPlayer(1, "Alex", -5, 0, 0, 0)],
                   max_combined_minutes=180, max_combined_appearances=6)
