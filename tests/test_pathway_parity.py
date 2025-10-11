"""Pathway parity board over declared categories."""

from seasonline.errors import InputError
from seasonline.pathway_parity import CategoryFact, parity_board
from tests.factories import refused


def test_parity_shares_gaps_and_verdicts() -> None:
    board = parity_board([
        CategoryFact("women", 10, 200, 90, 4000),
        CategoryFact("men", 12, 300, 132, 5000),
        CategoryFact("girls", 4, 0, 0, 1000),
    ])
    by_name = {line.parity_line_name: line for line in board.parity_board_lines}
    assert board.parity_board_total_players == 500
    assert by_name["women"].parity_line_player_share_bp == 4000
    assert by_name["women"].parity_line_verdict == "at_target"
    assert by_name["men"].parity_line_player_share_bp == 6000
    assert by_name["men"].parity_line_verdict == "above_target"
    assert by_name["girls"].parity_line_verdict == "teams_without_fixtures"
    assert by_name["girls"].parity_line_gap_bp == -1000
    assert board.parity_board_below_target == 1
    assert board.parity_board_lines[0].parity_line_name == "girls"


def test_parity_refusals() -> None:
    with refused("parity_no_categories", InputError):
        parity_board([])
    with refused("parity_category_duplicate", InputError):
        parity_board([CategoryFact("women", 1, 10, 2, 5000),
                      CategoryFact("women", 1, 10, 2, 5000)])
    with refused("parity_no_players", InputError):
        parity_board([CategoryFact("women", 1, 0, 0, 5000)])
    with refused("parity_target_out_of_range", InputError):
        parity_board([CategoryFact("women", 1, 10, 2, 10001)])
