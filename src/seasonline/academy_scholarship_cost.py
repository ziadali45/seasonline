"""Academy scholarship cost against declared budget.

Scholarship packages (fees, accommodation, stipend) price
per player-year; the board totals the cohort against the
declared academy budget with exact overrun cents.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ScholarshipBoard", "ScholarshipPackage", "scholarship_board")


class ScholarshipPackage(NamedTuple):
    """One scholar's declared annual package cost."""

    scholar_player: str
    scholar_fees_cents: int
    scholar_accommodation_cents: int
    scholar_stipend_cents: int


class ScholarshipBoard(NamedTuple):
    """Cohort cost against the declared budget."""

    scholar_players: int
    scholar_total_cents: int
    scholar_budget_used_bp: int
    scholar_overrun_cents: int
    scholar_verdict: str


def scholarship_board(packages: Sequence[ScholarshipPackage], *,
                      budget_cents: int) -> ScholarshipBoard:
    """Scholarship cohort cost against budget."""
    refuse_empty(packages, "scholarship_no_packages",
                 "no scholarship packages declared")
    refuse_negative("scholarship_budget_negative", "budget", budget_cents)
    total = 0
    for package in packages:
        refuse_negative("scholarship_cost_negative",
                        f"player {package.scholar_player!r}",
                        package.scholar_fees_cents,
                        package.scholar_accommodation_cents,
                        package.scholar_stipend_cents)
        total += (package.scholar_fees_cents
                  + package.scholar_accommodation_cents
                  + package.scholar_stipend_cents)
    overrun = max(0, total - budget_cents)
    verdict = "over_budget" if overrun else "within_budget"
    return ScholarshipBoard(len(packages), total,
                            basis_points_of(total, budget_cents),
                            overrun, verdict)
