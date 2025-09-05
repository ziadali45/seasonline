"""Accessible provision board."""

from seasonline.accessibility_provision import AccessRequirement, access_board
from seasonline.errors import InputError
from tests.factories import assert_refusals

REQ = AccessRequirement(500, 2000, 4)


def test_access_shortfalls_exact() -> None:
    board = access_board(crowd=9000, wheelchair_bays=15,
                         accessible_toilets=5, hearing_loop=True,
                         requirement=REQ)
    assert board.access_bays_needed == 18
    assert board.access_bays_short == 3
    assert board.access_toilets_needed == 5
    assert board.access_toilets_short == 0
    assert board.access_verdict == "provision_short"


def test_access_minimum_bays_and_loop() -> None:
    small = access_board(crowd=800, wheelchair_bays=4,
                         accessible_toilets=1, hearing_loop=True,
                         requirement=REQ)
    assert small.access_bays_needed == 4
    assert small.access_verdict == "provided"
    no_loop = access_board(crowd=800, wheelchair_bays=9,
                           accessible_toilets=2, hearing_loop=False,
                           requirement=REQ)
    assert no_loop.access_verdict == "hearing_loop_missing"


def test_access_refusals() -> None:
    assert_refusals([
        ("access_count_negative",
         lambda: access_board(
             crowd=-1, wheelchair_bays=0, accessible_toilets=0, hearing_loop=True,
             requirement=REQ)),
        ("access_ratio_not_positive",
         lambda: access_board(
             crowd=100, wheelchair_bays=1, accessible_toilets=1, hearing_loop=True,
             requirement=AccessRequirement(0, 2000, 4))),
    ], InputError)
