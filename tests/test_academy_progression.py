"""Academy cohort progression board."""

from seasonline.academy_progression import CohortStage, progression_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_progression_rates_and_binding_stage() -> None:
    board = progression_board([
        CohortStage("foundation", 60, 36, 24),
        CohortStage("youth development", 36, 18, 18),
        CohortStage("professional development", 18, 4, 14),
    ])
    rates = [line.progression_line_rate_bp
             for line in board.progression_lines]
    assert rates == [6000, 5000, 2222]
    assert board.progression_lines[2].progression_line_verdict == "below_floor"
    assert board.progression_binding_stage == "foundation"
    assert board.progression_overall_bp == 666


def test_progression_refusals() -> None:
    assert_refusals([
        ("progression_no_stages", lambda: progression_board([])),
        ("progression_count_negative",
         lambda: progression_board([CohortStage("foundation", -1, 0, 0)])),
    ], InputError)
