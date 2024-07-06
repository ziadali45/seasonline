"""Safeguarding concern triage: floors, deadlines and intake mix."""

import random
from datetime import date

from seasonline.errors import InputError
from seasonline.safeguarding import (
    CONCERN_CATEGORIES,
    CONCERN_SEVERITIES,
    concern_mix,
    triage_concern,
)
from tests.factories import assert_refusals

REPORTED = date(2027, 3, 1)


def test_category_floor_raises_calm_report() -> None:
    triage = triage_concern("sexual_harm", "low", reported_on=REPORTED)
    assert triage.concern_effective_severity == "high"
    assert triage.concern_floor_applied is True
    assert triage.concern_acknowledge_by == REPORTED
    assert triage.concern_risk_assessment_by == date(2027, 3, 3)
    assert triage.concern_referral_by == date(2027, 3, 3)
    assert triage.concern_review_by == date(2027, 3, 8)
    assert triage.concern_referral_to == "statutory_services"
    assert triage.concern_first_actions[0] == "separate_parties"


def test_low_environment_concern_keeps_low_timetable() -> None:
    triage = triage_concern("unsafe_environment", "low",
                            reported_on=REPORTED)
    assert triage.concern_effective_severity == "low"
    assert triage.concern_floor_applied is False
    assert triage.concern_acknowledge_by == date(2027, 3, 4)
    assert triage.concern_review_by == date(2027, 3, 29)
    assert triage.concern_referral_to == "venue_safety_officer"


def test_child_involved_raises_floor_to_medium() -> None:
    triage = triage_concern("other", "low", reported_on=REPORTED,
                            child_involved=True)
    assert triage.concern_effective_severity == "medium"
    assert triage.concern_acknowledge_by == date(2027, 3, 2)
    assert triage.concern_review_by == date(2027, 3, 15)


def test_immediate_danger_pins_critical_same_day() -> None:
    triage = triage_concern("bullying", "low", reported_on=REPORTED,
                            immediate_danger=True)
    assert triage.concern_effective_severity == "critical"
    assert triage.concern_referral_by == date(2027, 3, 2)
    assert triage.concern_first_actions[0] == "contact_emergency_services"
    assert (triage.concern_referral_to, triage.concern_immediate_danger) == (
        "statutory_services", True)


def test_concern_mix_exact_shares() -> None:
    triages = [
        triage_concern("bullying", "medium", reported_on=REPORTED),
        triage_concern("bullying", "critical", reported_on=REPORTED),
        triage_concern("neglect", "low", reported_on=REPORTED),
        triage_concern("other", "low", reported_on=REPORTED),
    ]
    mix = concern_mix(triages)
    assert [(line.mix_category, line.mix_concerns, line.mix_share_bp,
             line.mix_high_or_critical) for line in mix] == [
        ("bullying", 2, 5000, 1), ("neglect", 1, 2500, 0),
        ("other", 1, 2500, 0)]


def test_triage_refusals_and_deadline_order_property() -> None:
    refusal_cases = [
        ("concern_category", lambda: triage_concern(
            "rudeness", "low", reported_on=REPORTED)),
        ("concern_severity", lambda: triage_concern(
            "bullying", "severe", reported_on=REPORTED)),
        ("concern_mix_empty", lambda: concern_mix([])),
    ]
    assert_refusals(refusal_cases, InputError)
    rng = random.Random(20270301)
    for _ in range(200):
        triage = triage_concern(
            rng.choice(CONCERN_CATEGORIES), rng.choice(CONCERN_SEVERITIES),
            reported_on=REPORTED, child_involved=rng.random() < 0.5,
            immediate_danger=rng.random() < 0.25)
        assert triage.concern_acknowledge_by >= REPORTED
        assert triage.concern_acknowledge_by <= triage.concern_review_by
        assert triage.concern_referral_by <= triage.concern_review_by
        assert CONCERN_SEVERITIES.index(
            triage.concern_effective_severity) >= CONCERN_SEVERITIES.index(
                triage.concern_reported_severity)
