"""Data minimisation audit board."""

from seasonline.data_minimisation import FieldFact, minimisation_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_minimisation_fields_judged() -> None:
    board = minimisation_board([
        FieldFact("full_name", "registration", False, True, 500),
        FieldFact("date_of_birth", "eligibility", True, True, 500),
        FieldFact("medical_notes", "player safety", True, False, 120),
        FieldFact("favourite_colour", "", False, False, 300),
        FieldFact("marketing_opt_in", "marketing", False, True, 210),
    ])
    by_field = {line.minimisation_line_field: line
                for line in board.minimisation_lines}
    assert by_field["full_name"].minimisation_line_verdict == "justified"
    assert by_field["date_of_birth"].minimisation_line_verdict == "justified"
    assert by_field["medical_notes"].minimisation_line_verdict == (
        "sensitive_without_basis")
    assert by_field["favourite_colour"].minimisation_line_verdict == (
        "no_purpose")
    assert board.minimisation_unjustified == 2
    assert board.minimisation_sensitive_unbased == 1


def test_minimisation_clean_and_refusal() -> None:
    board = minimisation_board(
        [FieldFact("full_name", "registration", False, True, 10)])
    assert board.minimisation_unjustified == 0
    assert_refusals([("minimisation_no_fields",
                      lambda: minimisation_board([]))], InputError)
