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


def test_referral_escalation_ladder_exact() -> None:
    from seasonline.safeguarding import referral_escalation

    quiet = referral_escalation("club_welfare_officer", "medium",
                                as_of=REPORTED, days_waiting=3)
    assert (quiet.escalation_to, quiet.escalation_moved) == (
        "club_welfare_officer", False)
    assert quiet.escalation_response_by == date(2027, 3, 8)
    missed = referral_escalation("club_welfare_officer", "high",
                                 as_of=REPORTED, days_waiting=9,
                                 missed_deadline=True, repeat_concern=True)
    assert missed.escalation_to == "emergency_services"
    assert missed.escalation_reasons == (
        "deadline_missed", "repeat_concern", "silence_over_limit:9/7")
    assert missed.escalation_at_top is True
    conflicted = referral_escalation("club_welfare_officer", "low",
                                     as_of=REPORTED, days_waiting=0,
                                     conflict_of_interest=True)
    assert conflicted.escalation_to == "league_safeguarding_lead"
    danger = referral_escalation("league_safeguarding_lead", "low",
                                 as_of=REPORTED, days_waiting=0,
                                 immediate_danger=True)
    assert danger.escalation_to == "emergency_services"
    assert danger.escalation_response_by == REPORTED


def test_referral_escalation_refusals() -> None:
    from seasonline.safeguarding import referral_escalation

    escalation_cases = [
        ("referral_rung", lambda: referral_escalation(
            "head_coach", "low", as_of=REPORTED, days_waiting=0)),
        ("referral_severity", lambda: referral_escalation(
            "club_welfare_officer", "severe", as_of=REPORTED,
            days_waiting=0)),
        ("referral_waiting", lambda: referral_escalation(
            "club_welfare_officer", "low", as_of=REPORTED,
            days_waiting=-1)),
    ]
    assert_refusals(tuple(escalation_cases), InputError)


def test_concern_ageing_exact_board() -> None:
    from seasonline.safeguarding import ConcernCase, concern_ageing

    board = concern_ageing([
        ConcernCase(1, "bullying", "medium", date(2027, 2, 1),
                    "reported", date(2027, 2, 1)),
        ConcernCase(2, "other", "low", date(2027, 2, 25),
                    "acknowledged", date(2027, 2, 26)),
        ConcernCase(3, "neglect", "high", date(2026, 11, 1),
                    "closed", date(2026, 12, 1)),
    ], as_of=date(2027, 3, 1))
    by_id = {line.age_case_id: line for line in board.ageing_lines}
    assert by_id[1].age_days == 28
    assert by_id[1].age_bucket == "month"
    assert by_id[1].age_overdue_steps == ("acknowledge", "review")
    assert by_id[1].age_stale is True
    assert by_id[2].age_overdue_steps == ()
    assert by_id[3].age_bucket == "over_quarter"
    assert by_id[3].age_overdue_steps == ()
    assert (board.ageing_open, board.ageing_overdue,
            board.ageing_stale) == (2, 1, 1)
    assert board.ageing_overdue_bp == 3333
    assert board.ageing_oldest_open_days == 28


def test_concern_ageing_refusals() -> None:
    from seasonline.safeguarding import ConcernCase, concern_ageing

    ageing_case = ConcernCase(1, "bullying", "medium", REPORTED,
                              "reported", REPORTED)
    ageing_cases = [
        ("concern_ageing_empty", lambda: concern_ageing(
            [], as_of=REPORTED)),
        ("concern_ageing_duplicate", lambda: concern_ageing(
            [ageing_case, ageing_case], as_of=REPORTED)),
        ("concern_ageing_status", lambda: concern_ageing(
            [ageing_case._replace(case_status="pending")],
            as_of=REPORTED)),
        ("concern_ageing_future", lambda: concern_ageing(
            [ageing_case], as_of=date(2027, 2, 1))),
    ]
    assert_refusals(tuple(ageing_cases), InputError)


def test_closure_checklist_exact_items() -> None:
    from seasonline.safeguarding import ClosureFacts, closure_checklist

    ready = closure_checklist(ClosureFacts(
        "bullying", "medium", "investigating", False, False, False,
        True, True, True, True, 10))
    assert ready.closure_ready is True
    assert ready.closure_required == (
        "actions_complete", "review_held", "reporter_informed",
        "subject_informed")
    blocked = closure_checklist(ClosureFacts(
        "sexual_harm", "critical", "referred", True, False, False,
        True, False, True, False, 5))
    assert blocked.closure_ready is False
    assert blocked.closure_missing == (
        "review_held", "risk_assessed", "support_plan",
        "minimum_open_period:5/28")
    assert blocked.closure_early is True
    closed = closure_checklist(ClosureFacts(
        "other", "low", "closed", False, False, False,
        True, True, True, True, 40))
    assert closed.closure_missing == ("already_closed",)


def test_closure_checklist_refusals() -> None:
    from seasonline.safeguarding import ClosureFacts, closure_checklist

    closure_facts = ClosureFacts(
        closure_category="bullying", closure_severity="medium",
        closure_status="investigating", closure_referral_made=False,
        closure_risk_assessed=False, closure_support_plan=False,
        closure_reporter_informed=True, closure_subject_informed=True,
        closure_actions_complete=True, closure_review_held=True,
        closure_days_open=10)
    closure_cases = [
        ("closure_category", lambda: closure_checklist(
            closure_facts._replace(closure_category="rudeness"))),
        ("closure_days_open", lambda: closure_checklist(
            closure_facts._replace(closure_days_open=-1))),
    ]
    assert_refusals(tuple(closure_cases), InputError)
