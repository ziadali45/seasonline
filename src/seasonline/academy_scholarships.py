"""Academy scholarship allocation and renewal review.

Combined score weights merit at sixty percent and need at
forty, in integer basis points.  Allocation is greedy in
combined-score order: each applicant takes the richest tier
they qualify for with cap and budget left, falling to a
cheaper tier rather than losing out.  The rest waitlist in
rank order with the reason named.  Money is integer cents.
"""

from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.money import basis_points_of

__all__ = ("ScholarshipAllocation", "ScholarshipApplicant", "ScholarshipAward",
           "ScholarshipTier", "ScholarshipTierLine", "ScholarshipWait",
           "allocate_scholarships")

_MERIT_WEIGHT = 60
_NEED_WEIGHT = 40
_MAX_COMBINED_BP = 10000


class ScholarshipApplicant(NamedTuple):
    """One applicant's declared merit and need scores, 0..100."""

    applicant_name: str
    applicant_merit: int
    applicant_need: int


class ScholarshipTier(NamedTuple):
    """One award tier: amount, recipient cap, qualifying score."""

    tier_name: str
    tier_award_cents: int
    tier_cap: int
    tier_min_combined_bp: int


class ScholarshipAward(NamedTuple):
    """One funded applicant, in allocation rank order."""

    award_rank: int
    award_applicant: str
    award_combined_bp: int
    award_tier: str
    award_cents: int


class ScholarshipWait(NamedTuple):
    """One unfunded applicant with the reason they wait."""

    wait_rank: int
    wait_applicant: str
    wait_combined_bp: int
    wait_reason: str


class ScholarshipTierLine(NamedTuple):
    """Recipients and spend against one tier's cap."""

    line_tier: str
    line_awarded: int
    line_cap: int
    line_spent_cents: int
    line_cap_remaining: int


class ScholarshipAllocation(NamedTuple):
    """Whole allocation: awards, waitlist, tier lines, totals."""

    allocation_budget_cents: int
    allocation_spent_cents: int
    allocation_remaining_cents: int
    allocation_utilisation_bp: int
    allocation_awarded: int
    allocation_waitlisted: int
    allocation_verdict: str
    allocation_awards: tuple[ScholarshipAward, ...]
    allocation_waitlist: tuple[ScholarshipWait, ...]
    allocation_tier_lines: tuple[ScholarshipTierLine, ...]


def _refuse(bad: bool, code: str, message: str) -> None:
    if bad:
        raise RefusalError(code, message)


def _combined_bp(applicant: ScholarshipApplicant) -> int:
    return (applicant.applicant_merit * _MERIT_WEIGHT
            + applicant.applicant_need * _NEED_WEIGHT)


def _validate(applicants: Sequence[ScholarshipApplicant],
              tiers: Sequence[ScholarshipTier], budget_cents: int) -> None:
    _refuse(not applicants, "scholarship_no_applicants", "no applicants declared")
    _refuse(not tiers, "scholarship_no_tiers", "no award tiers declared")
    _refuse(budget_cents <= 0, "scholarship_budget_not_positive", "budget not positive")
    seen: set[str] = set()
    for applicant in applicants:
        _refuse(not applicant.applicant_name.strip(),
                "scholarship_applicant_name_blank", "applicant name blank")
        _refuse(applicant.applicant_name in seen,
                "scholarship_applicant_duplicate",
                f"applicant {applicant.applicant_name!r} declared twice")
        seen.add(applicant.applicant_name)
        _refuse(not 0 <= applicant.applicant_merit <= 100
                or not 0 <= applicant.applicant_need <= 100,
                "scholarship_score_out_of_range",
                f"applicant {applicant.applicant_name!r} scores must lie in 0..100")
    seen.clear()
    for tier in tiers:
        _refuse(not tier.tier_name.strip(), "scholarship_tier_name_blank",
                "tier name blank")
        _refuse(tier.tier_name in seen, "scholarship_tier_duplicate",
                f"tier {tier.tier_name!r} declared twice")
        seen.add(tier.tier_name)
        _refuse(tier.tier_award_cents <= 0, "scholarship_award_not_positive",
                f"tier {tier.tier_name!r} award must be positive")
        _refuse(tier.tier_cap <= 0, "scholarship_cap_not_positive",
                f"tier {tier.tier_name!r} cap must be positive")
        _refuse(not 0 <= tier.tier_min_combined_bp <= _MAX_COMBINED_BP,
                "scholarship_threshold_out_of_range",
                f"tier {tier.tier_name!r} threshold must lie in 0..10000")
    for richer, cheaper in pairwise(tiers):
        _refuse(richer.tier_award_cents <= cheaper.tier_award_cents,
                "scholarship_tiers_unordered",
                "tiers must be declared richest first")
        _refuse(richer.tier_min_combined_bp < cheaper.tier_min_combined_bp,
                "scholarship_thresholds_unordered",
                "richer tiers must not demand a lower score")


def _wait_reason(combined_bp: int, tiers: Sequence[ScholarshipTier],
                 cap_left: dict[str, int]) -> str:
    qualifying = [tier for tier in tiers
                  if combined_bp >= tier.tier_min_combined_bp]
    if not qualifying:
        return "below_minimum"
    if any(cap_left[tier.tier_name] for tier in qualifying):
        return "budget_exhausted"
    return "tier_caps_full"


def allocate_scholarships(
    applicants: Sequence[ScholarshipApplicant],
    tiers: Sequence[ScholarshipTier],
    *,
    budget_cents: int,
) -> ScholarshipAllocation:
    """Greedy allocation by combined score under caps and budget.

    Rank ties break on merit, then need, then name, so the order
    is total and repeatable.  An applicant who qualifies for a
    rich tier that is full or unaffordable is offered the next
    tier down in the same pass; only when no qualifying tier can
    fund them do they waitlist, with the binding reason named.
    """
    _validate(applicants, tiers, budget_cents)
    ranked = sorted(applicants, key=lambda a: (-_combined_bp(a),
                                               -a.applicant_merit,
                                               -a.applicant_need,
                                               a.applicant_name))
    cap_left = {tier.tier_name: tier.tier_cap for tier in tiers}
    tier_spent = {tier.tier_name: 0 for tier in tiers}
    awards: list[ScholarshipAward] = []
    waitlist: list[ScholarshipWait] = []
    remaining = budget_cents
    for rank, applicant in enumerate(ranked, start=1):
        combined = _combined_bp(applicant)
        chosen = next((tier for tier in tiers
                       if combined >= tier.tier_min_combined_bp
                       and cap_left[tier.tier_name]
                       and tier.tier_award_cents <= remaining), None)
        if chosen is None:
            waitlist.append(ScholarshipWait(
                rank, applicant.applicant_name, combined,
                _wait_reason(combined, tiers, cap_left)))
            continue
        cap_left[chosen.tier_name] -= 1
        tier_spent[chosen.tier_name] += chosen.tier_award_cents
        remaining -= chosen.tier_award_cents
        awards.append(ScholarshipAward(rank, applicant.applicant_name,
                                       combined, chosen.tier_name,
                                       chosen.tier_award_cents))
    spent = budget_cents - remaining
    verdict = ("fully_allocated" if not waitlist else
               "budget_exhausted" if any(w.wait_reason == "budget_exhausted"
                                         for w in waitlist) else "waitlisted")
    tier_lines = tuple(
        ScholarshipTierLine(tier.tier_name, tier.tier_cap - cap_left[tier.tier_name],
                            tier.tier_cap, tier_spent[tier.tier_name],
                            cap_left[tier.tier_name])
        for tier in tiers)
    return ScholarshipAllocation(
        budget_cents, spent, remaining, basis_points_of(spent, budget_cents),
        len(awards), len(waitlist), verdict, tuple(awards), tuple(waitlist),
        tier_lines)
