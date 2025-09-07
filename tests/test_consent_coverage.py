"""Consent coverage board."""

from seasonline.consent_coverage import ConsentPurpose, consent_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_consent_coverage_per_purpose() -> None:
    board = consent_board([
        ConsentPurpose("registration", 500, 500, True),
        ConsentPurpose("photography", 500, 430, True),
        ConsentPurpose("marketing", 500, 210, False),
        ConsentPurpose("medical sharing", 500, 495, True),
    ])
    by_purpose = {line.consent_line_purpose: line
                  for line in board.consent_lines}
    assert by_purpose["registration"].consent_line_verdict == "complete"
    assert by_purpose["photography"].consent_line_coverage_bp == 8600
    assert by_purpose["photography"].consent_line_missing == 70
    assert by_purpose["photography"].consent_line_verdict == "required_gap"
    assert by_purpose["marketing"].consent_line_verdict == "optional_gap"
    assert board.consent_required_gaps == 2
    assert board.consent_players_missing == 365
    assert board.consent_lines[0].consent_line_purpose == "marketing"


def test_consent_over_recorded_named() -> None:
    board = consent_board([ConsentPurpose("registration", 10, 11, True)])
    assert board.consent_lines[0].consent_line_verdict == "over_recorded"
    assert board.consent_lines[0].consent_line_missing == -1
    assert board.consent_players_missing == 0


def test_consent_refusals() -> None:
    assert_refusals([
        ("consent_no_purposes", lambda: consent_board([])),
        ("consent_count_negative",
         lambda: consent_board([ConsentPurpose("registration", -1, 0, True)])),
    ], InputError)
