"""Team formation viability board."""

from seasonline.errors import InputError
from seasonline.team_formation import TeamProposal, formation_board
from tests.factories import refused


def test_formation_blockers_named() -> None:
    board = formation_board((
        TeamProposal("Girls U14", 16, 14, 1, 1, 18, 14),
        TeamProposal("Girls U12", 9, 12, 0, 1, 10, 14),
        TeamProposal("Boys U10", 15, 12, 1, 0, 16, 14),
    ))
    by_name = {line.formation_name: line for line in board.formation_lines}
    assert by_name["Girls U14"].formation_verdict == "viable"
    assert by_name["Girls U12"].formation_blockers == (
        "players_short", "no_qualified_coach", "fixtures_short")
    assert by_name["Girls U12"].formation_players_short == 3
    assert by_name["Girls U12"].formation_fixtures_short == 4
    assert by_name["Boys U10"].formation_blockers == ("no_venue_slot",)
    assert board.formation_viable == 1 and board.formation_blocked == 2


def test_formation_refusals() -> None:
    with refused("formation_no_proposals", InputError):
        formation_board([])
    with refused("formation_count_negative", InputError):
        formation_board([TeamProposal("X", -1, 12, 1, 1, 14, 14)])
