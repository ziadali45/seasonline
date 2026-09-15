"""Academy scholarship allocation and renewal."""

from seasonline.academy_scholarships import (
    ScholarshipApplicant,
    ScholarshipRenewal,
    ScholarshipRenewalCase,
    ScholarshipTier,
    allocate_scholarships,
    review_scholarship_renewals,
)
from seasonline.errors import RefusalError
from tests.factories import refusal_batch

APPLICANTS = (
    ScholarshipApplicant("Ana", 95, 90), ScholarshipApplicant("Ben", 90, 80),
    ScholarshipApplicant("Cleo", 85, 95), ScholarshipApplicant("Dan", 70, 60),
    ScholarshipApplicant("Eve", 60, 50), ScholarshipApplicant("Fay", 40, 30),
)
TIERS = (
    ScholarshipTier("full", 500000, 1, 8500),
    ScholarshipTier("half", 250000, 2, 7000),
    ScholarshipTier("bursary", 100000, 2, 5000),
)


def test_greedy_allocation_exact_outcome() -> None:
    result = allocate_scholarships(APPLICANTS, TIERS, budget_cents=1100000)
    assert [(a.award_rank, a.award_applicant, a.award_combined_bp,
             a.award_tier, a.award_cents) for a in result.allocation_awards] == [
        (1, "Ana", 9300, "full", 500000), (2, "Cleo", 8900, "half", 250000),
        (3, "Ben", 8600, "half", 250000), (4, "Dan", 6600, "bursary", 100000)]
    assert [(w.wait_rank, w.wait_applicant, w.wait_reason)
            for w in result.allocation_waitlist] == [
        (5, "Eve", "budget_exhausted"), (6, "Fay", "below_minimum")]
    assert (result.allocation_spent_cents, result.allocation_remaining_cents,
            result.allocation_utilisation_bp) == (1100000, 0, 10000)
    assert (result.allocation_awarded, result.allocation_waitlisted) == (4, 2)
    assert result.allocation_verdict == "budget_exhausted"
    lines = {line.line_tier: line for line in result.allocation_tier_lines}
    assert (lines["full"].line_awarded, lines["full"].line_cap_remaining) == (1, 0)
    assert lines["half"].line_spent_cents == 500000
    assert (lines["bursary"].line_awarded,
            lines["bursary"].line_cap_remaining) == (1, 1)


def test_downgrade_caps_and_tie_breaks() -> None:
    # Full tier is unaffordable, so Ana falls to half rather than waiting.
    tight = allocate_scholarships(APPLICANTS[:2], TIERS, budget_cents=300000)
    assert [(a.award_applicant, a.award_tier) for a in tight.allocation_awards] == [
        ("Ana", "half")]
    assert (tight.allocation_remaining_cents,
            tight.allocation_utilisation_bp) == (50000, 8333)
    # Caps bind before budget: one place, three qualifiers.
    capped = allocate_scholarships(
        APPLICANTS[:3], (ScholarshipTier("full", 500000, 1, 8500),),
        budget_cents=9000000)
    assert [w.wait_reason for w in capped.allocation_waitlist] == [
        "tier_caps_full", "tier_caps_full"]
    assert capped.allocation_verdict == "waitlisted"
    # Equal combined scores break on merit, then name.
    tied = allocate_scholarships(
        (ScholarshipApplicant("Zed", 60, 80), ScholarshipApplicant("Amy", 80, 50),
         ScholarshipApplicant("Bea", 80, 50)),
        (ScholarshipTier("bursary", 100000, 3, 5000),), budget_cents=300000)
    assert [a.award_applicant for a in tied.allocation_awards] == [
        "Amy", "Bea", "Zed"]
    assert (tied.allocation_verdict, tied.allocation_waitlist) == (
        "fully_allocated", ())


def test_allocation_refusals() -> None:
    one = APPLICANTS[:1]
    bad_app = lambda a: allocate_scholarships((a,), TIERS, budget_cents=1)  # noqa: E731
    bad_tier = lambda t: allocate_scholarships(one, (t,), budget_cents=1)  # noqa: E731
    with refusal_batch("scholarship_allocation", RefusalError) as batch:
        batch.case("scholarship_no_applicants",
                   lambda: allocate_scholarships((), TIERS, budget_cents=1))
        batch.case("scholarship_no_tiers",
                   lambda: allocate_scholarships(one, (), budget_cents=1))
        batch.case("scholarship_budget_not_positive",
                   lambda: allocate_scholarships(one, TIERS, budget_cents=0))
        batch.case("scholarship_applicant_duplicate",
                   lambda: allocate_scholarships(one + one, TIERS, budget_cents=1))
        batch.case("scholarship_applicant_name_blank",
                   lambda: bad_app(ScholarshipApplicant(" ", 1, 1)))
        batch.case("scholarship_score_out_of_range",
                   lambda: bad_app(ScholarshipApplicant("Ana", 101, 1)))
        batch.case("scholarship_tier_duplicate",
                   lambda: allocate_scholarships(one, TIERS + TIERS[:1],
                                                 budget_cents=1))
        batch.case("scholarship_award_not_positive",
                   lambda: bad_tier(ScholarshipTier("x", 0, 1, 0)))
        batch.case("scholarship_cap_not_positive",
                   lambda: bad_tier(ScholarshipTier("x", 1, 0, 0)))
        batch.case("scholarship_threshold_out_of_range",
                   lambda: bad_tier(ScholarshipTier("x", 1, 1, 10001)))
        batch.case("scholarship_tiers_unordered", lambda: allocate_scholarships(
            one, (ScholarshipTier("a", 100, 1, 0),
                  ScholarshipTier("b", 100, 1, 0)), budget_cents=1))
        batch.case("scholarship_thresholds_unordered",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("a", 200, 1, 0),
                             ScholarshipTier("b", 100, 1, 5000)), budget_cents=1))


CASES = (ScholarshipRenewalCase("Ana", 500001, 80, 9200, 1, 70),
         ScholarshipRenewalCase("Ben", 250000, 57, 9000, 0, 60),
         ScholarshipRenewalCase("Cleo", 250000, 40, 7000, 9, 20),
         ScholarshipRenewalCase("Dan", 100000, 70, 8600, 0, 60),
         ScholarshipRenewalCase("Eve", 100000, 70, 9000, 4, 60))


def _review(cases=CASES, **criteria: int) -> ScholarshipRenewal:
    values = dict(min_merit=60, min_attendance_bp=8500,
                  max_disciplinary_points=3, min_need=40)
    values.update(criteria)
    return review_scholarship_renewals(cases, **values)


def test_renewal_verdicts_funding_and_reasons() -> None:
    review = _review()
    assert (review.review_renewed, review.review_probation,
            review.review_withdrawn) == (2, 2, 1)
    assert (review.review_funding_cents,
            review.review_withheld_cents) == (775001, 425000)
    assert review.review_verdict == "withdrawals_present"
    assert [(line.renewal_name, line.renewal_verdict, line.renewal_funding_cents)
            for line in review.review_lines] == [
        ("Cleo", "withdraw", 0), ("Ben", "probation", 125000),
        ("Eve", "probation", 50000), ("Ana", "renew", 500001),
        ("Dan", "renew", 100000)]
    lines = {line.renewal_name: line for line in review.review_lines}
    assert lines["Cleo"].renewal_reasons == (
        "merit_below_minimum", "attendance_below_minimum",
        "disciplinary_over_limit", "need_below_minimum")
    assert lines["Ben"].renewal_reasons == ("merit_below_minimum",)
    assert lines["Ana"].renewal_reasons == ()
    assert lines["Ben"].renewal_withheld_cents == 125000


def test_renewal_marginal_edges_and_refusals() -> None:
    # Exactly at each marginal edge still probations; one past withdraws.
    edge = _review((ScholarshipRenewalCase("Fay", 99999, 55, 8500, 3, 40),))
    assert edge.review_lines[0].renewal_verdict == "probation"
    assert edge.review_lines[0].renewal_funding_cents == 49999
    assert edge.review_verdict == "probation_present"
    past = _review((ScholarshipRenewalCase("Fay", 99999, 54, 8500, 3, 40),))
    assert past.review_lines[0].renewal_verdict == "withdraw"
    clean = _review(CASES[:1])
    assert clean.review_verdict == "all_renewed"
    with refusal_batch("scholarship_renewal", RefusalError) as batch:
        batch.case("scholarship_no_renewal_cases", lambda: _review(()))
        batch.case("scholarship_criteria_out_of_range",
                   lambda: _review(min_merit=101))
        batch.case("scholarship_case_duplicate", lambda: _review(CASES[:1] * 2))
        batch.case("scholarship_case_name_blank", lambda: _review(
            (ScholarshipRenewalCase(" ", 1, 1, 1, 0, 1),)))
        batch.case("scholarship_award_not_positive", lambda: _review(
            (ScholarshipRenewalCase("Ana", 0, 1, 1, 0, 1),)))
        batch.case("scholarship_case_out_of_range", lambda: _review(
            (ScholarshipRenewalCase("Ana", 1, 1, 10001, 0, 1),)))
