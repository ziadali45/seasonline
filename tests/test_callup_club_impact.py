"""Club call-up impact board."""

from seasonline.callup_club_impact import ClubImpact, impact_board
from seasonline.errors import InputError
from tests.factories import refused


def test_impact_share_and_goalkeeper_verdicts() -> None:
    board = impact_board((
        ClubImpact("Alpha", 25, 5, 1, 3),
        ClubImpact("Beta", 20, 9, 0, 2),
        ClubImpact("Gamma", 22, 2, 2, 2),
    ))
    by_club = {line.impact_line_club: line for line in board.impact_lines}
    assert by_club["Alpha"].impact_line_share_bp == 2000
    assert by_club["Alpha"].impact_line_verdict == "absorbable"
    assert by_club["Alpha"].impact_line_remaining == 20
    assert by_club["Beta"].impact_line_share_bp == 4500
    assert by_club["Beta"].impact_line_verdict == "over_share_cap"
    assert by_club["Gamma"].impact_line_verdict == "no_goalkeeper_left"
    assert board.impact_over_cap == 2 and board.impact_total_called == 16
    assert board.impact_lines[0].impact_line_club == "Beta"


def test_impact_refusals() -> None:
    with refused("impact_no_clubs", InputError):
        impact_board([])
    with refused("impact_called_exceeds_squad", InputError):
        impact_board([ClubImpact("Alpha", 10, 11, 0, 1)])
    with refused("impact_cap_out_of_range", InputError):
        impact_board([ClubImpact("Alpha", 10, 1, 0, 1)], share_cap_bp=0)
