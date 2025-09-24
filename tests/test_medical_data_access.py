"""Medical data access board."""

from seasonline.errors import InputError
from seasonline.medical_data_access import MedicalGrant, medical_access_board
from tests.factories import assert_refusals


def test_medical_access_against_ceilings() -> None:
    board = medical_access_board([
        MedicalGrant("physio", "full_notes", 120),
        MedicalGrant("coach", "full_notes", 500),
        MedicalGrant("manager", "summary", 500),
        MedicalGrant("registrar", "fitness_status", 500),
        MedicalGrant("safeguarding_lead", "summary", 40),
    ])
    by_role = {line.medical_line_role: line for line in board.medical_lines}
    assert by_role["physio"].medical_line_verdict == "within_ceiling"
    assert by_role["coach"].medical_line_verdict == "over_ceiling"
    assert by_role["manager"].medical_line_verdict == "within_ceiling"
    assert by_role["registrar"].medical_line_verdict == "over_ceiling"
    assert by_role["safeguarding_lead"].medical_line_verdict == (
        "within_ceiling")
    assert board.medical_over_ceiling == 2
    assert board.medical_exposed_records == 1000


def test_medical_access_all_within() -> None:
    board = medical_access_board([MedicalGrant("doctor", "summary", 10)])
    assert board.medical_over_ceiling == 0
    assert board.medical_exposed_records == 0


def test_medical_access_refusals() -> None:
    assert_refusals([
        ("medical_access_no_grants", lambda: medical_access_board([])),
        ("medical_access_role_unknown",
         lambda: medical_access_board(
             [MedicalGrant("sponsor", "none", 0)])),
        ("medical_access_level_unknown",
         lambda: medical_access_board(
             [MedicalGrant("coach", "everything", 0)])),
        ("medical_access_count_negative",
         lambda: medical_access_board(
             [MedicalGrant("coach", "none", -1)])),
    ], InputError)
