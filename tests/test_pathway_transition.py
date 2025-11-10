"""Band transition board over declared bands."""

from datetime import date

import pytest

from seasonline.errors import InputError
from seasonline.pathway_transition import (
    BandFact,
    TransitionPlayer,
    transition_board,
)
from tests.factories import refused

BANDS = (BandFact("U14", 13), BandFact("U16", 15), BandFact("U18", 17))
CUTOFF = date(2027, 9, 1)


def _player(pid: int, born: date, band: str) -> TransitionPlayer:
    return TransitionPlayer(pid, f"Player {pid}", born, band)


def test_transition_destinations_and_counts() -> None:
    board = transition_board((
        _player(1, date(2014, 10, 2), "U14"),   # 12 at cutoff, retained
        _player(2, date(2013, 5, 1), "U14"),    # 14, moves to U16
        _player(3, date(2009, 1, 20), "U18"),   # 18, graduates
        _player(4, date(2011, 9, 1), "U16"),    # exactly 16, moves U18
    ), BANDS, next_cutoff=CUTOFF)
    by_id = {line.trans_line_player_id: line for line in board.trans_board_lines}
    assert by_id[1].trans_line_verdict == "retained"
    assert by_id[2].trans_line_to_band == "U16"
    assert by_id[3].trans_line_verdict == "graduating"
    assert by_id[3].trans_line_to_band is None
    assert by_id[4].trans_line_age_next == 16 and by_id[4].trans_line_to_band == "U18"
    assert (board.trans_board_retained, board.trans_board_moving_up,
            board.trans_board_graduating) == (1, 2, 1)
    assert board.trans_board_retention_basis_points == 7500
    assert board.trans_board_destination_counts == (("U14", 1), ("U16", 1), ("U18", 1))


def test_transition_refusals() -> None:
    with refused("transition_no_players", InputError):
        transition_board([], BANDS, next_cutoff=CUTOFF)
    with refused("transition_unknown_band", InputError):
        transition_board([_player(1, date(2014, 1, 1), "U15")], BANDS,
                         next_cutoff=CUTOFF)
    with refused("transition_band_ceiling_duplicate", InputError):
        transition_board([_player(1, date(2014, 1, 1), "U14")],
                         (BandFact("A", 13), BandFact("B", 13)),
                         next_cutoff=CUTOFF)
    with refused("date_of_birth_future", InputError):
        transition_board([_player(1, date(2028, 1, 1), "U14")], BANDS,
                         next_cutoff=CUTOFF)


@pytest.mark.parametrize("born,expected", [
    (date(2013, 9, 1), "U16"), (date(2013, 9, 2), "U14"),
    (date(2009, 9, 2), "U18"),
])
def test_transition_cutoff_boundary(born: date, expected: str) -> None:
    board = transition_board([_player(9, born, "U14")], BANDS,
                             next_cutoff=CUTOFF)
    assert board.trans_board_lines[0].trans_line_to_band == expected
