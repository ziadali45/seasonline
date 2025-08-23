"""Academy trial funnel board."""

from seasonline.academy_trials import TrialSource, trial_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_trial_conversion_per_source() -> None:
    board = trial_board([
        TrialSource("scouted", 40, 16, 10),
        TrialSource("schools", 80, 12, 6),
        TrialSource("open day", 200, 10, 4),
    ])
    by_source = {line.trial_line_source: line for line in board.trial_lines}
    assert by_source["scouted"].trial_line_offer_rate_bp == 4000
    assert by_source["scouted"].trial_line_sign_rate_bp == 2500
    assert by_source["scouted"].trial_line_verdict == "converting"
    assert by_source["open day"].trial_line_sign_rate_bp == 200
    assert by_source["open day"].trial_line_verdict == "low_conversion"
    assert board.trial_overall_sign_bp == 625
    assert board.trial_lines[0].trial_line_source == "open day"


def test_trial_refusals() -> None:
    assert_refusals([
        ("trial_no_sources", lambda: trial_board([])),
        ("trial_count_negative",
         lambda: trial_board([TrialSource("scouted", -1, 0, 0)])),
    ], InputError)
