"""Volunteer training currency board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.volunteer_training import VolunteerCert, training_board
from tests.factories import refused

MATCHDAY = date(2026, 9, 12)


def test_training_currency_verdicts() -> None:
    board = training_board([
        VolunteerCert("Alex", "safeguarding lead", "safeguarding",
                      date(2026, 9, 1)),
        VolunteerCert("Ben", "first aider", "first aid", date(2026, 10, 1)),
        VolunteerCert("Cal", "turnstile", "safety briefing", None),
        VolunteerCert("Dee", "announcer", "safety briefing",
                      date(2027, 3, 1)),
    ], matchday=MATCHDAY)
    by_name = {line.training_line_volunteer: line
               for line in board.training_lines}
    assert by_name["Alex"].training_line_verdict == "expired"
    assert by_name["Alex"].training_line_days_left == -11
    assert by_name["Ben"].training_line_verdict == "expiring_soon"
    assert by_name["Ben"].training_line_days_left == 19
    assert by_name["Cal"].training_line_verdict == "missing"
    assert by_name["Dee"].training_line_verdict == "current"
    assert (board.training_expired, board.training_expiring_soon,
            board.training_missing) == (1, 1, 1)
    assert board.training_lines[0].training_line_volunteer == "Alex"


def test_training_refusals() -> None:
    with refused("training_no_certs", InputError):
        training_board([], matchday=MATCHDAY)
    with refused("training_warning_negative", InputError):
        training_board([VolunteerCert("Alex", "lead", "cert", MATCHDAY)],
                       matchday=MATCHDAY, warning_days=-1)
