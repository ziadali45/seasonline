"""Festival rotation fairness board."""

from seasonline.errors import InputError
from seasonline.festival_rotation import festival_board
from tests.factories import refused

TEAMS = ("Alpha", "Beta", "Gamma", "Delta", "Echo")


def test_festival_fair_and_unfair_rotations() -> None:
    board = festival_board(TEAMS, [
        (("Alpha", "Beta"), ("Gamma", "Delta")),
        (("Alpha", "Gamma"), ("Beta", "Echo")),
        (("Alpha", "Beta"), ("Delta", "Echo")),
    ])
    by_team = {line.line_team: line for line in board.board_lines}
    assert by_team["Alpha"].line_matches == 3
    assert by_team["Alpha"].line_repeat_opponents == 1
    assert by_team["Alpha"].line_verdict == "repeat_opponents"
    assert by_team["Gamma"].line_byes == 1
    assert by_team["Gamma"].line_verdict == "fair_rotation"
    assert board.board_rounds == 3
    assert board.board_action_needed >= 2


def test_festival_back_to_back_byes() -> None:
    board = festival_board(TEAMS, [
        (("Alpha", "Beta"), ("Gamma", "Delta")),
        (("Alpha", "Gamma"), ("Beta", "Delta")),
    ])
    echo = next(line for line in board.board_lines if line.line_team == "Echo")
    assert echo.line_byes == 2 and echo.line_back_to_back_byes == 1
    assert echo.line_verdict == "back_to_back_byes"


def test_festival_refusals() -> None:
    with refused("festival_self_pairing", InputError):
        festival_board(TEAMS, [(("Alpha", "Alpha"),)])
    with refused("festival_unknown_team", InputError):
        festival_board(TEAMS, [(("Alpha", "Zeta"),)])
    with refused("festival_team_twice_in_round", InputError):
        festival_board(TEAMS, [(("Alpha", "Beta"), ("Alpha", "Gamma"))])
    with refused("festival_no_rounds", InputError):
        festival_board(TEAMS, [])
