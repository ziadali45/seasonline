"""Venue sustainability certification board."""

from seasonline.errors import InputError
from seasonline.sustainability_certification import (
    CertificationCriterion,
    certification_board,
)
from tests.factories import assert_refusals

CRITERIA = (
    CertificationCriterion("energy metering", 20, True, True),
    CertificationCriterion("waste diversion", 20, True, True),
    CertificationCriterion("water recycling", 15, False, True),
    CertificationCriterion("travel plan", 15, False, False),
    CertificationCriterion("biodiversity plan", 15, False, True),
    CertificationCriterion("plastics phase-out", 15, False, True),
)


def test_certification_score_and_verdict() -> None:
    board = certification_board(CRITERIA)
    assert board.certify_score_bp == 8500
    assert board.certify_mandatory_failed == ()
    assert board.certify_verdict == "certified"
    by_name = {line.certify_line_criterion: line
               for line in board.certify_lines}
    assert by_name["travel plan"].certify_line_verdict == "failed"
    assert by_name["energy metering"].certify_line_verdict == "passed"


def test_certification_mandatory_gate_beats_score() -> None:
    criteria = (
        CertificationCriterion("energy metering", 10, True, False),
        CertificationCriterion("waste diversion", 90, False, True),
    )
    board = certification_board(criteria)
    assert board.certify_score_bp == 9000
    assert board.certify_mandatory_failed == ("energy metering",)
    assert board.certify_verdict == "mandatory_criteria_failed"


def test_certification_below_threshold() -> None:
    criteria = (
        CertificationCriterion("energy metering", 50, True, True),
        CertificationCriterion("travel plan", 50, False, False),
    )
    board = certification_board(criteria)
    assert board.certify_score_bp == 5000
    assert board.certify_verdict == "below_threshold"


def test_certification_threshold_declared() -> None:
    board = certification_board(CRITERIA, threshold_bp=9000)
    assert board.certify_verdict == "below_threshold"


def test_certification_refusals() -> None:
    assert_refusals([
        ("certification_no_criteria", lambda: certification_board([])),
        ("certification_weight_negative",
         lambda: certification_board(
             [CertificationCriterion("energy", -1, True, True)])),
    ], InputError)
