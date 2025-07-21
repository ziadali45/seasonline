"""Volunteer retention board."""

from seasonline.errors import InputError
from seasonline.volunteer_retention import retention_board
from tests.factories import refused


def test_retention_rate_and_recruitment_gap() -> None:
    board = retention_board(previous=40, returning=26, new=8)
    assert board.retention_lapsed == 14
    assert board.retention_current == 34
    assert board.retention_rate_bp == 6500
    assert board.retention_recruits_to_hold == 6
    assert board.retention_verdict == "shrinking"


def test_retention_below_target_but_growing() -> None:
    board = retention_board(previous=40, returning=24, new=20)
    assert board.retention_current == 44
    assert board.retention_rate_bp == 6000
    assert board.retention_verdict == "below_target"
    healthy = retention_board(previous=40, returning=32, new=8)
    assert healthy.retention_verdict == "retaining"
    assert healthy.retention_recruits_to_hold == 0


def test_retention_refusals() -> None:
    with refused("retention_no_previous", InputError):
        retention_board(previous=0, returning=0, new=5)
    with refused("retention_returning_exceeds", InputError):
        retention_board(previous=10, returning=11, new=0)
    with refused("retention_count_negative", InputError):
        retention_board(previous=10, returning=-1, new=0)
