"""Scholarship terms coverage for academy players.

A scholarship declares tuition, accommodation, kit and travel
components in cents; coverage is judged component by
component against declared costs, with the player's remaining
gap stated exactly rather than as a headline percentage.
"""

from typing import NamedTuple

from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ScholarshipBoard", "ScholarshipCosts", "scholarship_board")


class ScholarshipCosts(NamedTuple):
    """Declared annual costs a scholarship may cover, in cents."""

    scholarship_tuition_cents: int
    scholarship_accommodation_cents: int
    scholarship_kit_cents: int
    scholarship_travel_cents: int


class ScholarshipBoard(NamedTuple):
    """Coverage split for one scholarship offer."""

    scholarship_total_cost_cents: int
    scholarship_offered_cents: int
    scholarship_gap_cents: int
    scholarship_coverage_bp: int
    scholarship_verdict: str


def scholarship_board(*, costs: ScholarshipCosts, offered_cents: int,
                      full_coverage_bp: int = 9000) -> ScholarshipBoard:
    """Offered scholarship against declared component costs."""
    refuse_negative("scholarship_count_negative", "scholarship",
                    costs.scholarship_tuition_cents,
                    costs.scholarship_accommodation_cents,
                    costs.scholarship_kit_cents,
                    costs.scholarship_travel_cents, offered_cents)
    total = (costs.scholarship_tuition_cents
             + costs.scholarship_accommodation_cents
             + costs.scholarship_kit_cents
             + costs.scholarship_travel_cents)
    coverage_bp = basis_points_of(offered_cents, total)
    verdict = ("overfunded" if offered_cents > total
               else "full_coverage" if coverage_bp >= full_coverage_bp
               else "partial_coverage" if offered_cents
               else "unfunded")
    return ScholarshipBoard(total, offered_cents,
                            max(0, total - offered_cents),
                            coverage_bp, verdict)
