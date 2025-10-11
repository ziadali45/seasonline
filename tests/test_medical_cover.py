"""Medical cover board."""

from seasonline.errors import InputError
from seasonline.medical_cover import MedicalRequirement, medical_board
from tests.factories import assert_refusals

REQ = MedicalRequirement(1000, 5000, 10000, 5000)


def test_medical_shortfalls_exact() -> None:
    board = medical_board(crowd=12000, first_aiders=10, paramedics=3,
                          ambulances=1, medical_room=True, requirement=REQ)
    assert board.medical_first_aiders_needed == 12
    assert board.medical_first_aiders_short == 2
    assert board.medical_paramedics_needed == 3
    assert board.medical_paramedics_short == 0
    assert board.medical_ambulances_needed == 2
    assert board.medical_ambulances_short == 1
    assert board.medical_room_required is True
    assert board.medical_verdict == "cover_short"


def test_medical_covered_and_room_missing() -> None:
    covered = medical_board(crowd=4000, first_aiders=4, paramedics=1,
                            ambulances=1, medical_room=False, requirement=REQ)
    assert covered.medical_verdict == "covered"
    assert covered.medical_room_required is False
    missing = medical_board(crowd=6000, first_aiders=6, paramedics=2,
                            ambulances=1, medical_room=False, requirement=REQ)
    assert missing.medical_verdict == "room_missing"


def test_medical_refusals() -> None:
    assert_refusals([
        ("medical_count_negative",
         lambda: medical_board(crowd=-1, first_aiders=0, paramedics=0,
                               ambulances=0, medical_room=False,
                               requirement=REQ)),
        ("medical_ratio_not_positive",
         lambda: medical_board(
             crowd=100, first_aiders=1, paramedics=1, ambulances=1,
             medical_room=False,
             requirement=MedicalRequirement(0, 5000, 10000, 5000))),
    ], InputError)
