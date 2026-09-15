"""Academy scholarship allocation and renewal review.

Combined score weights merit sixty percent, need forty, in
basis points.  Allocation is greedy in combined-score order:
each applicant takes the richest qualifying tier with cap and
budget left, else a cheaper one.  The rest waitlist in rank
order with the reason named.  Money is integer cents.
"""

from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.money import basis_points_of

__all__ = ("ScholarshipAllocation", "ScholarshipApplicant", "ScholarshipAward",
           "ScholarshipRenewal", "ScholarshipRenewalCase", "ScholarshipRenewalLine",
           "ScholarshipTier", "ScholarshipTierLine", "ScholarshipWait",
           "allocate_scholarships", "review_scholarship_renewals")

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


def _check_name(name: str, seen: set[str], blank: str, duplicate: str) -> None:
    _refuse(not name.strip(), blank, "name must not be blank")
    _refuse(name in seen, duplicate, f"{name!r} declared twice")
    seen.add(name)


def _combined_bp(applicant: ScholarshipApplicant) -> int:
    return applicant.applicant_merit * 60 + applicant.applicant_need * 40


def _validate(applicants: Sequence[ScholarshipApplicant],
              tiers: Sequence[ScholarshipTier], budget: int) -> None:
    _refuse(not applicants, "scholarship_no_applicants", "no applicants declared")
    _refuse(not tiers, "scholarship_no_tiers", "no award tiers declared")
    _refuse(budget <= 0, "scholarship_budget_not_positive", "budget not positive")
    seen: set[str] = set()
    for applicant in applicants:
        _check_name(applicant.applicant_name, seen,
                    "scholarship_applicant_name_blank", "scholarship_applicant_duplicate")
        _refuse(not 0 <= applicant.applicant_merit <= 100
                or not 0 <= applicant.applicant_need <= 100,
                "scholarship_score_out_of_range",
                f"applicant {applicant.applicant_name!r} scores must lie in 0..100")
    seen.clear()
    for tier in tiers:
        _check_name(tier.tier_name, seen, "scholarship_tier_name_blank",
                    "scholarship_tier_duplicate")
        _refuse(tier.tier_award_cents <= 0, "scholarship_award_not_positive",
                f"tier {tier.tier_name!r} award not positive")
        _refuse(tier.tier_cap <= 0, "scholarship_cap_not_positive",
                f"tier {tier.tier_name!r} cap not positive")
        _refuse(not 0 <= tier.tier_min_combined_bp <= _MAX_COMBINED_BP,
                "scholarship_threshold_out_of_range",
                f"tier {tier.tier_name!r} threshold must lie in 0..10000")
    for richer, cheaper in pairwise(tiers):
        _refuse(richer.tier_award_cents <= cheaper.tier_award_cents,
                "scholarship_tiers_unordered", "tiers must be richest first")
        _refuse(richer.tier_min_combined_bp < cheaper.tier_min_combined_bp,
                "scholarship_thresholds_unordered", "richer tier, lower score")


def _wait_reason(combined_bp: int, tiers: Sequence[ScholarshipTier],
                 cap_left: dict[str, int]) -> str:
    qualifying = [t for t in tiers if combined_bp >= t.tier_min_combined_bp]
    if not qualifying:
        return "below_minimum"
    return ("budget_exhausted" if any(cap_left[t.tier_name] for t in qualifying)
            else "tier_caps_full")


def allocate_scholarships(applicants: Sequence[ScholarshipApplicant],
                          tiers: Sequence[ScholarshipTier], *,
                          budget_cents: int) -> ScholarshipAllocation:
    """Greedy allocation by combined score under caps and budget.

    Rank ties break on merit, then need, then name.  A rich tier
    that is full or unaffordable falls through to the next tier
    in the same pass; only then does an applicant waitlist.
    """
    _validate(applicants, tiers, budget_cents)
    ranked = sorted(applicants, key=lambda a: (-_combined_bp(a), -a.applicant_merit,
                                               -a.applicant_need, a.applicant_name))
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
            waitlist.append(ScholarshipWait(rank, applicant.applicant_name, combined,
                                            _wait_reason(combined, tiers, cap_left)))
            continue
        cap_left[chosen.tier_name] -= 1
        tier_spent[chosen.tier_name] += chosen.tier_award_cents
        remaining -= chosen.tier_award_cents
        awards.append(ScholarshipAward(rank, applicant.applicant_name, combined,
                                       chosen.tier_name, chosen.tier_award_cents))
    spent = budget_cents - remaining
    verdict = ("fully_allocated" if not waitlist else "budget_exhausted" if
               any(w.wait_reason == "budget_exhausted" for w in waitlist)
               else "waitlisted")
    tier_lines = tuple(ScholarshipTierLine(
        tier.tier_name, tier.tier_cap - cap_left[tier.tier_name], tier.tier_cap,
        tier_spent[tier.tier_name], cap_left[tier.tier_name]) for tier in tiers)
    return ScholarshipAllocation(
        budget_cents, spent, remaining, basis_points_of(spent, budget_cents),
        len(awards), len(waitlist), verdict, tuple(awards), tuple(waitlist), tier_lines)


class ScholarshipRenewalCase(NamedTuple):
    """One current scholar's renewal evidence for the year."""

    case_name: str
    case_award_cents: int
    case_merit: int
    case_attendance_bp: int
    case_disciplinary_points: int
    case_need: int


class ScholarshipRenewalLine(NamedTuple):
    """Renewal verdict, failed criteria and funding for one scholar."""

    renewal_name: str
    renewal_verdict: str
    renewal_reasons: tuple[str, ...]
    renewal_funding_cents: int
    renewal_withheld_cents: int


class ScholarshipRenewal(NamedTuple):
    """Whole cohort renewal review, worst verdicts first."""

    review_renewed: int
    review_probation: int
    review_withdrawn: int
    review_funding_cents: int
    review_withheld_cents: int
    review_verdict: str
    review_lines: tuple[ScholarshipRenewalLine, ...]


def review_scholarship_renewals(cases: Sequence[ScholarshipRenewalCase], *,
                                min_merit: int, min_attendance_bp: int,
                                max_disciplinary_points: int,
                                min_need: int) -> ScholarshipRenewal:
    """Renew, probation or withdraw each scholar against criteria.

    One marginal failure (merit/need within five, attendance
    within 500bp, discipline over by at most two) earns probation
    at half funding; wider or repeated failure withdraws it.
    """
    _refuse(not cases, "scholarship_no_renewal_cases", "no renewal cases declared")
    _refuse(not 0 <= min_merit <= 100 or not 0 <= min_need <= 100
            or not 0 <= min_attendance_bp <= _MAX_COMBINED_BP
            or max_disciplinary_points < 0, "scholarship_criteria_out_of_range",
            "renewal criteria out of range")
    seen: set[str] = set()
    lines: list[ScholarshipRenewalLine] = []
    for case in cases:
        _check_name(case.case_name, seen, "scholarship_case_name_blank",
                    "scholarship_case_duplicate")
        _refuse(case.case_award_cents <= 0, "scholarship_award_not_positive",
                f"scholar {case.case_name!r} award must be positive")
        _refuse(not 0 <= case.case_merit <= 100 or not 0 <= case.case_need <= 100
                or not 0 <= case.case_attendance_bp <= _MAX_COMBINED_BP
                or case.case_disciplinary_points < 0, "scholarship_case_out_of_range",
                f"scholar {case.case_name!r} evidence out of range")
        failures = (
            ("merit_below_minimum", case.case_merit < min_merit,
             case.case_merit >= min_merit - 5),
            ("attendance_below_minimum", case.case_attendance_bp < min_attendance_bp,
             case.case_attendance_bp >= min_attendance_bp - 500),
            ("disciplinary_over_limit",
             case.case_disciplinary_points > max_disciplinary_points,
             case.case_disciplinary_points <= max_disciplinary_points + 2),
            ("need_below_minimum", case.case_need < min_need,
             case.case_need >= min_need - 5))
        failed = [(reason, marginal) for reason, bad, marginal in failures if bad]
        if not failed:
            verdict, funding = "renew", case.case_award_cents
        elif len(failed) == 1 and failed[0][1]:
            verdict, funding = "probation", case.case_award_cents // 2
        else:
            verdict, funding = "withdraw", 0
        lines.append(ScholarshipRenewalLine(
            case.case_name, verdict, tuple(reason for reason, _ in failed),
            funding, case.case_award_cents - funding))
    order = {"withdraw": 0, "probation": 1, "renew": 2}
    lines.sort(key=lambda line: (order[line.renewal_verdict], line.renewal_name))
    counts = {v: sum(line.renewal_verdict == v for line in lines) for v in order}
    verdict = ("withdrawals_present" if counts["withdraw"] else
               "probation_present" if counts["probation"] else "all_renewed")
    return ScholarshipRenewal(
        counts["renew"], counts["probation"], counts["withdraw"],
        sum(line.renewal_funding_cents for line in lines),
        sum(line.renewal_withheld_cents for line in lines), verdict, tuple(lines))
