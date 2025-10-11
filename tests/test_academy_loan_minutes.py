"""Academy loan minutes board."""

from seasonline.academy_loan_minutes import LoanSpell, loan_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_loan_development_verdicts() -> None:
    board = loan_board([
        LoanSpell("Alex", "Rovers", 4, 900, 12, 12),
        LoanSpell("Ben", "United", 5, 180, 6, 12),
        LoanSpell("Cal", "Town", 6, 800, 10, 12),
    ], min_level=5)
    by_name = {line.loan_line_player: line for line in board.loan_lines}
    assert by_name["Alex"].loan_line_verdict == "level_too_low"
    assert by_name["Alex"].loan_line_minutes_per_week_bp == 7500
    assert by_name["Ben"].loan_line_minutes_per_week_bp == 1500
    assert by_name["Ben"].loan_line_verdict == "minutes_below_floor"
    assert by_name["Cal"].loan_line_verdict == "developing"
    assert board.loan_below_floor == 2


def test_loan_refusals() -> None:
    assert_refusals([
        ("loan_no_spells", lambda: loan_board([], min_level=5)),
        ("loan_count_negative",
         lambda: loan_board([LoanSpell("Alex", "Rovers", 4, -1, 0, 1)],
                            min_level=5)),
    ], InputError)
