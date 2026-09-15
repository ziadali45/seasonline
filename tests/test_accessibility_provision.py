"""Accessible provision board."""

from seasonline.accessibility_provision import AccessibilityRequirement, accessibility_board
from tests.factories import refusal_batch

REQ = AccessibilityRequirement(500, 2000, 4)


def test_access_shortfalls_exact() -> None:
    board = accessibility_board(crowd=9000, wheelchair_bays=15,
                         accessible_toilets=5, hearing_loop=True,
                         requirement=REQ)
    assert board.accessibility_bays_needed == 18
    assert board.accessibility_bays_short == 3
    assert board.accessibility_toilets_needed == 5
    assert board.accessibility_toilets_short == 0
    assert board.accessibility_verdict == "provision_short"


def test_access_minimum_bays_and_loop() -> None:
    small = accessibility_board(crowd=800, wheelchair_bays=4,
                         accessible_toilets=1, hearing_loop=True,
                         requirement=REQ)
    assert small.accessibility_bays_needed == 4
    assert small.accessibility_verdict == "provided"
    no_loop = accessibility_board(crowd=800, wheelchair_bays=9,
                           accessible_toilets=2, hearing_loop=False,
                           requirement=REQ)
    assert no_loop.accessibility_verdict == "hearing_loop_missing"


def test_access_refusals() -> None:
    with refusal_batch("accessibility_refusals") as batch:
        batch.case("accessibility_count_negative",
         lambda: accessibility_board(
             crowd=-1, wheelchair_bays=0, accessible_toilets=0, hearing_loop=True,
             requirement=REQ))
        batch.case("accessibility_ratio_not_positive",
         lambda: accessibility_board(
             crowd=100, wheelchair_bays=1, accessible_toilets=1, hearing_loop=True,
             requirement=AccessibilityRequirement(0, 2000, 4)))
