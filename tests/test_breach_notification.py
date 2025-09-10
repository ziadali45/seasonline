"""Breach notification board."""

from datetime import datetime

from seasonline.breach_notification import BreachFact, breach_board
from seasonline.errors import InputError
from tests.factories import assert_refusals

AS_OF = datetime(2026, 11, 5, 12, 0)


def test_breach_clocks_judged() -> None:
    board = breach_board([
        BreachFact("BR-1", datetime(2026, 11, 1, 9, 0),
                   datetime(2026, 11, 2, 9, 0),
                   datetime(2026, 11, 3, 9, 0), 40),
        BreachFact("BR-2", datetime(2026, 11, 1, 9, 0),
                   datetime(2026, 11, 5, 10, 0),
                   datetime(2026, 11, 5, 11, 0), 120),
        BreachFact("BR-3", datetime(2026, 11, 4, 12, 0),
                   datetime(2026, 11, 5, 10, 0), None, 15),
    ], as_of=AS_OF)
    by_ref = {line.breach_line_reference: line
              for line in board.breach_lines}
    assert by_ref["BR-1"].breach_line_regulator_hours_bp == 2400
    assert by_ref["BR-1"].breach_line_verdict == "notified"
    assert by_ref["BR-2"].breach_line_regulator_hours_bp == 9700
    assert by_ref["BR-2"].breach_line_verdict == "regulator_late"
    assert by_ref["BR-3"].breach_line_verdict == "players_not_notified"
    assert board.breach_late == 1
    assert board.breach_players_affected == 175


def test_breach_pending_regulator() -> None:
    board = breach_board([
        BreachFact("BR-4", datetime(2026, 11, 5, 6, 0), None,
                   datetime(2026, 11, 5, 10, 0), 3),
    ], as_of=AS_OF)
    assert board.breach_lines[0].breach_line_regulator_hours_bp == 600
    assert board.breach_lines[0].breach_line_verdict == "regulator_pending"


def test_breach_refusals() -> None:
    assert_refusals([("breach_no_breaches",
                      lambda: breach_board([], as_of=AS_OF))], InputError)
