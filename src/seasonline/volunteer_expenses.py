"""Volunteer expense claims against declared policy caps.

Travel is reimbursed per declared kilometre rate, meals to a
declared cap; claims above policy are split into payable and
excess exactly, never silently trimmed to the cap.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("ClaimFact", "ExpenseBoard", "ExpenseLine", "expense_board")


class ClaimFact(NamedTuple):
    """One volunteer's declared expense claim."""

    claim_volunteer: str
    claim_travel_km: int
    claim_meals_cents: int
    claim_other_cents: int


class ExpenseLine(NamedTuple):
    """Payable/excess split for one claim."""

    expense_line_volunteer: str
    expense_line_claimed_cents: int
    expense_line_payable_cents: int
    expense_line_excess_cents: int
    expense_line_verdict: str


class ExpenseBoard(NamedTuple):
    """All claims with payable and excess totals."""

    expense_lines: tuple[ExpenseLine, ...]
    expense_payable_cents: int
    expense_excess_cents: int


def expense_board(claims: Sequence[ClaimFact], *,
                  travel_rate_cents_per_km: int,
                  meal_cap_cents: int) -> ExpenseBoard:
    """Policy split per claim: payable and excess stated."""
    refuse_empty(claims, "expense_no_claims", "no expense claims supplied")
    refuse_negative("expense_policy_negative", "expense policy",
                    travel_rate_cents_per_km, meal_cap_cents)
    lines: list[ExpenseLine] = []
    payable_total = excess_total = 0
    for claim in claims:
        refuse_negative("expense_claim_negative",
                        f"volunteer {claim.claim_volunteer!r}",
                        claim.claim_travel_km, claim.claim_meals_cents,
                        claim.claim_other_cents)
        travel = claim.claim_travel_km * travel_rate_cents_per_km
        meals_payable = min(claim.claim_meals_cents, meal_cap_cents)
        claimed = travel + claim.claim_meals_cents + claim.claim_other_cents
        payable = travel + meals_payable
        excess = claimed - payable
        payable_total += payable
        excess_total += excess
        lines.append(ExpenseLine(
            claim.claim_volunteer, claimed, payable, excess,
            "excess_present" if excess else "within_policy"))
    lines.sort(key=lambda line: -line.expense_line_excess_cents)
    return ExpenseBoard(tuple(lines), payable_total, excess_total)
