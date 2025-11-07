"""Coach ratio board over declared bands."""

from seasonline.errors import InputError
from seasonline.pathway_coach_ratio import BandStaffing, ratio_board
from tests.factories import refused


def test_ratio_verdicts_and_shortfalls() -> None:
    board = ratio_board((
        BandStaffing("U12", 24, 3, 1, 8, 1),
        BandStaffing("U14", 30, 3, 0, 8, 1),
        BandStaffing("U16", 18, 0, 0, 10, 1),
    ))
    by_band = {line.ratio_line_band: line for line in board.ratio_board_lines}
    assert by_band["U12"].ratio_line_verdict == "staffed"
    assert by_band["U12"].ratio_line_players_per_coach_bp == 800
    assert by_band["U14"].ratio_line_coaches_short == 1
    assert by_band["U14"].ratio_line_leads_short == 1
    assert by_band["U14"].ratio_line_verdict == "short_coaches_and_leads"
    assert by_band["U16"].ratio_line_verdict == "uncoached"
    assert board.ratio_board_action_needed == 2


def test_ratio_refusals() -> None:
    with refused("ratio_no_bands", InputError):
        ratio_board([])
    with refused("ratio_cap_not_positive", InputError):
        ratio_board([BandStaffing("U12", 10, 1, 1, 0, 1)])
    with refused("ratio_count_negative", InputError):
        ratio_board([BandStaffing("U12", -1, 1, 1, 8, 1)])
