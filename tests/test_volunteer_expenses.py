"""Volunteer expense policy board."""

from seasonline.errors import InputError
from seasonline.volunteer_expenses import ClaimFact, expense_board
from tests.factories import refused


def test_expense_payable_excess_split() -> None:
    board = expense_board([
        ClaimFact("Alex", 40, 1800, 0),
        ClaimFact("Ben", 10, 900, 500),
    ], travel_rate_cents_per_km=45, meal_cap_cents=1200)
    by_name = {line.expense_line_volunteer: line
               for line in board.expense_lines}
    assert by_name["Alex"].expense_line_claimed_cents == 3600
    assert by_name["Alex"].expense_line_payable_cents == 3000
    assert by_name["Alex"].expense_line_excess_cents == 600
    assert by_name["Ben"].expense_line_payable_cents == 1350
    assert by_name["Ben"].expense_line_excess_cents == 500
    assert board.expense_payable_cents == 4350
    assert board.expense_excess_cents == 1100


def test_expense_within_policy_and_refusals() -> None:
    board = expense_board([ClaimFact("Alex", 10, 1000, 0)],
                          travel_rate_cents_per_km=45, meal_cap_cents=1200)
    assert board.expense_lines[0].expense_line_verdict == "within_policy"
    with refused("expense_no_claims", InputError):
        expense_board([], travel_rate_cents_per_km=45, meal_cap_cents=1200)
    with refused("expense_claim_negative", InputError):
        expense_board([ClaimFact("Alex", -1, 0, 0)],
                      travel_rate_cents_per_km=45, meal_cap_cents=1200)
