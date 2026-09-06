"""Academy scholarship allocation and renewal."""

from seasonline.academy_scholarships import (
    ScholarshipApplicant,
    ScholarshipTier,
    allocate_scholarships,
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
    assert result.allocation_spent_cents == 1100000
    assert result.allocation_remaining_cents == 0
    assert result.allocation_utilisation_bp == 10000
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
    assert tight.allocation_remaining_cents == 50000
    assert tight.allocation_utilisation_bp == 8333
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
    assert tied.allocation_verdict == "fully_allocated"
    assert tied.allocation_waitlist == ()


def test_allocation_refusals() -> None:
    one = APPLICANTS[:1]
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
                   lambda: allocate_scholarships(
                       (ScholarshipApplicant(" ", 1, 1),), TIERS, budget_cents=1))
        batch.case("scholarship_score_out_of_range",
                   lambda: allocate_scholarships(
                       (ScholarshipApplicant("Ana", 101, 1),), TIERS,
                       budget_cents=1))
        batch.case("scholarship_tier_duplicate",
                   lambda: allocate_scholarships(one, TIERS + TIERS[:1],
                                                 budget_cents=1))
        batch.case("scholarship_award_not_positive",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("x", 0, 1, 0),), budget_cents=1))
        batch.case("scholarship_cap_not_positive",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("x", 1, 0, 0),), budget_cents=1))
        batch.case("scholarship_threshold_out_of_range",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("x", 1, 1, 10001),), budget_cents=1))
        batch.case("scholarship_tiers_unordered",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("a", 100, 1, 0),
                             ScholarshipTier("b", 100, 1, 0)), budget_cents=1))
        batch.case("scholarship_thresholds_unordered",
                   lambda: allocate_scholarships(
                       one, (ScholarshipTier("a", 200, 1, 0),
                             ScholarshipTier("b", 100, 1, 5000)), budget_cents=1))
