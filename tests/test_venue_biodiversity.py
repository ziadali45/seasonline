"""Venue biodiversity board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.venue_biodiversity import (
    BiodiversityAction,
    biodiversity_board,
)
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_biodiversity_actions_judged() -> None:
    board = biodiversity_board([
        BiodiversityAction("wildflower bank", date(2026, 9, 1),
                           date(2026, 8, 28), True),
        BiodiversityAction("nest boxes", date(2026, 9, 15),
                           date(2026, 10, 1), True),
        BiodiversityAction("pond margin", date(2026, 10, 1),
                           date(2026, 9, 30), False),
        BiodiversityAction("hedgerow", date(2026, 10, 15), None, True),
        BiodiversityAction("tree planting", date(2027, 2, 1), None, True),
    ], as_of=AS_OF)
    by_action = {line.bio_line_action: line for line in board.bio_lines}
    assert by_action["wildflower bank"].bio_line_verdict == "completed"
    assert by_action["nest boxes"].bio_line_days_overdue == 16
    assert by_action["nest boxes"].bio_line_verdict == "completed_late"
    assert by_action["pond margin"].bio_line_verdict == (
        "completed_unmonitored")
    assert by_action["hedgerow"].bio_line_days_overdue == 17
    assert by_action["hedgerow"].bio_line_verdict == "overdue"
    assert by_action["tree planting"].bio_line_verdict == "scheduled"
    assert board.bio_overdue == 1
    assert board.bio_unverified == 1


def test_biodiversity_refusals() -> None:
    assert_refusals([("biodiversity_no_actions",
                      lambda: biodiversity_board([], as_of=AS_OF))],
                    InputError)
