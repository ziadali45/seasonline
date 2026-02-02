"""Exact date tests for renewals, clearances, coverage, officials, licensing."""
from datetime import date, timedelta

import pytest

from seasonline import compliance_calendar as cc
from tests.factories import refusal_batch

TODAY = date(2026, 9, 1)
MATCH = date(2026, 9, 12)
CR, LC = cc.ClearanceRecord, cc.LicensingCriterion

@pytest.mark.parametrize("days_left,status,escalation,reminder_offsets", [
    (200, "current", "none", (110, 170, 193, 200)),
    (91, "current", "none", (1, 61, 84, 91)),
    (90, "watch", "owner", (0, 60, 83, 90)),
    (31, "watch", "owner", (1, 24, 31)),
    (30, "due_soon", "owner", (0, 23, 30)),
    (8, "due_soon", "owner", (1, 8)),
    (7, "critical", "manager", (0, 7)),
    (0, "critical", "manager", (0,)),
    (-1, "overdue", "manager", (0,)),
    (-7, "overdue", "manager", (0,)),
    (-8, "overdue", "compliance_lead", (0,)),
    (-30, "overdue", "compliance_lead", (0,)),
    (-31, "overdue", "board", (0,)),
    (-365, "overdue", "board", (0,)),])
def test_document_renewal_lead_tiers(days_left, status, escalation, reminder_offsets) -> None:
    plan = cc.document_renewal_plan("club secretary", TODAY + timedelta(days=days_left), TODAY)
    assert (plan.status, plan.escalation, plan.days_until_expiry) == (status, escalation, days_left)
    assert tuple((day - TODAY).days for day in plan.reminder_dates) == reminder_offsets
    assert (plan.next_action_on - TODAY).days == reminder_offsets[0]

def test_document_renewal_exact_reminder_dates_and_owner_stripped() -> None:
    plan = cc.document_renewal_plan("  registrar  ", date(2026, 11, 30), TODAY)
    assert plan.owner == "registrar"
    assert plan.reminder_dates == (date(2026, 9, 1), date(2026, 10, 31),
                                   date(2026, 11, 23), date(2026, 11, 30))
    assert plan.next_action_on == TODAY

def test_clearance_tier_one_full_set_valid_until_earliest_kind() -> None:
    records = (CR("cardiac", date(2026, 1, 10), date(2027, 1, 9)),
               CR("concussion_baseline", date(2026, 8, 1), date(2027, 7, 31)),
               CR("musculoskeletal", date(2026, 3, 1), date(2026, 12, 31),
                  frozenset({"no_heading"})))
    verdict = cc.clearance_verdict(1, records, MATCH, frozenset({"no_contact"}))
    assert verdict.eligible is True
    assert verdict.required_kinds == ("cardiac", "concussion_baseline", "musculoskeletal")
    assert verdict.valid_until == date(2026, 12, 31)
    assert (verdict.missing_kinds, verdict.lapsed_kinds, verdict.incompatible_kinds) == ((), (), ())

def test_clearance_inclusive_boundaries_and_latest_usable_expiry() -> None:
    same_day = cc.clearance_verdict(3, (CR("cardiac", MATCH, MATCH),), MATCH)
    assert (same_day.eligible, same_day.valid_until) == (True, MATCH)
    renewed = cc.clearance_verdict(3, (CR("cardiac", date(2026, 1, 1), date(2026, 10, 1)),
                                       CR("cardiac", date(2026, 9, 1), date(2027, 2, 1))), MATCH)
    assert renewed.valid_until == date(2027, 2, 1)

def test_clearance_missing_lapsed_and_incompatible_classification() -> None:
    cardiac = CR("cardiac", date(2026, 1, 1), date(2027, 1, 1))
    missing = cc.clearance_verdict(2, (cardiac,), MATCH)
    assert (missing.eligible, missing.missing_kinds, missing.valid_until) == \
        (False, ("musculoskeletal",), None)
    expired = cc.clearance_verdict(3, (CR("cardiac", date(2025, 9, 12), date(2026, 9, 11)),), MATCH)
    assert expired.lapsed_kinds == ("cardiac",)
    not_yet = cc.clearance_verdict(3, (CR("cardiac", date(2026, 9, 13), date(2027, 9, 13)),), MATCH)
    assert (not_yet.lapsed_kinds, not_yet.missing_kinds) == (("cardiac",), ())
    banned = CR("cardiac", date(2026, 1, 1), date(2027, 1, 1), frozenset({"no_contact"}))
    musculo = CR("musculoskeletal", date(2026, 1, 1), date(2027, 1, 1))
    clash = cc.clearance_verdict(2, (banned, musculo), MATCH, frozenset({"no_contact"}))
    assert (clash.incompatible_kinds, clash.lapsed_kinds) == (("cardiac",), ())
    tier_one_gap = cc.clearance_verdict(1, (musculo,), MATCH)
    assert tier_one_gap.missing_kinds == ("cardiac", "concussion_baseline")

def test_clearance_alternative_record_extra_kind_and_unbanned_restriction() -> None:
    restricted = CR("cardiac", date(2026, 1, 1), date(2027, 1, 1), frozenset({"no_contact"}))
    clean = CR("cardiac", date(2026, 6, 1), date(2026, 12, 1), frozenset({"knee_brace"}))
    verdict = cc.clearance_verdict(3, (restricted, clean), MATCH, frozenset({"no_contact"}))
    assert (verdict.eligible, verdict.valid_until) == (True, date(2026, 12, 1))
    expired_banned = CR("cardiac", date(2025, 1, 1), date(2026, 1, 1), frozenset({"no_contact"}))
    lapsed = cc.clearance_verdict(3, (expired_banned,), MATCH, frozenset({"no_contact"}))
    assert (lapsed.lapsed_kinds, lapsed.incompatible_kinds) == (("cardiac",), ())
    general = CR("general", date(2026, 1, 1), date(2027, 1, 1))
    vision = CR("vision", date(2024, 1, 1), date(2025, 1, 1))
    tier_four = cc.clearance_verdict(4, (general, vision), MATCH)
    assert tier_four.eligible is True
    assert tier_four.required_kinds == ("general",)

JAN1 = date(2027, 1, 1)

@pytest.mark.parametrize("season_end,coverages,expected", [
    (30, ((0, 9), (10, 19)), (20, 11, ((20, 30),), 6451, 11)),
    (30, ((-15, 9), (4, 14), (90, 99)), (15, 16, ((15, 30),), 4838, 16)),
    (27, (), (0, 28, ((0, 27),), 0, 28)),
    (29, ((-31, 60),), (30, 0, (), 10000, 0)),
    (30, ((5, 9), (20, 24)), (10, 21, ((0, 4), (10, 19), (25, 30)), 3225, 10)),
    (0, ((0, 0),), (1, 0, (), 10000, 0)),
    (19, ((9, 19), (0, 4), (2, 3)), (16, 4, ((5, 8),), 8000, 4)),
    (30, ((30, 30),), (1, 30, ((0, 29),), 322, 30)),
    (13, ((0, 13), (3, 5)), (14, 0, (), 10000, 0)),])
def test_coverage_gaps_union_clip_and_adjacency(season_end, coverages, expected) -> None:
    intervals = tuple((JAN1 + timedelta(days=s), JAN1 + timedelta(days=e)) for s, e in coverages)
    report = cc.coverage_gaps(JAN1, JAN1 + timedelta(days=season_end), intervals)
    gap_offsets = tuple(((s - JAN1).days, (e - JAN1).days) for s, e in report.gaps)
    assert (report.covered_days, report.uncovered_days, gap_offsets,
            report.coverage_basis_points, report.longest_gap_days) == expected

def test_coverage_gaps_leap_day_and_full_season_dates() -> None:
    leap = cc.coverage_gaps(date(2028, 2, 1), date(2028, 2, 29),
                            ((date(2028, 2, 1), date(2028, 2, 28)),))
    assert leap.gaps == ((date(2028, 2, 29), date(2028, 2, 29)),)
    assert (leap.covered_days, leap.coverage_basis_points) == (28, 9655)
    season = cc.coverage_gaps(date(2026, 9, 1), date(2027, 5, 31),
                              ((date(2026, 9, 1), date(2027, 5, 31)),))
    assert (season.covered_days, season.uncovered_days, season.gaps) == (273, 0, ())

@pytest.mark.parametrize("level,required,expires,assessed,max_age,expected", [
    (5, 5, 0, -365, 365, (True, (), 0, 365, 0)),
    (6, 5, 170, 0, 365, (True, (), 170, 0, 365)),
    (4, 5, 90, -30, 365, (False, ("level_below_required",), 90, 30, 335)),
    (5, 5, -1, -30, 365, (False, ("qualification_expired",), -1, 30, 335)),
    (5, 5, 90, -366, 365, (False, ("assessment_stale",), 90, 366, -1)),
    (5, 5, 90, 1, 365, (False, ("assessment_in_future",), 90, -1, 366)),
    (2, 6, -254, -985, 365, (False, ("level_below_required", "qualification_expired",
                                      "assessment_stale"), -254, 985, -620)),
    (5, 5, 30, -90, 90, (True, (), 30, 90, 0)),
    (5, 5, 30, -91, 90, (False, ("assessment_stale",), 30, 91, -1)),])
def test_official_gate_level_expiry_and_recency(level, required, expires, assessed,
                                                max_age, expected) -> None:
    gate = cc.official_gate(level, required, MATCH + timedelta(days=expires),
                            MATCH + timedelta(days=assessed), MATCH, max_age)
    assert (gate.may_officiate, gate.reasons, gate.qualification_days_left,
            gate.assessment_age_days, (gate.assessment_valid_until - MATCH).days) == expected

def test_official_gate_exact_calendar_dates() -> None:
    gate = cc.official_gate(6, 5, date(2027, 3, 1), MATCH, MATCH)
    assert gate.qualification_days_left == 170
    assert gate.assessment_valid_until == date(2027, 9, 12)

@pytest.mark.parametrize("score,threshold,passed,band", [
    (7000, 7000, True, "pass"), (6999, 7000, False, "fail"),
    (8000, 7000, True, "merit"), (7999, 7000, True, "pass"),
    (9000, 7000, True, "distinction"), (8999, 7000, True, "merit"),
    (9200, 9500, False, "fail"), (10000, 10000, True, "distinction"),
    (0, 1, False, "fail"),])
def test_licensing_bands_and_threshold_boundary(score, threshold, passed, band) -> None:
    result = cc.licensing_score((LC("finance", 1, score),), threshold)
    assert (result.weighted_score_bp, result.passed, result.band) == (score, passed, band)
    assert (result.mandatory_failures, result.total_weight) == ((), 1)

def test_licensing_weighted_score_floors() -> None:
    criteria = (LC("safeguarding", 3, 9000, True, 6000), LC("finance", 2, 8000, True, 5000),
                LC("facilities", 1, 6000))
    result = cc.licensing_score(criteria)
    assert (result.weighted_score_bp, result.passed, result.band, result.total_weight) == \
        (8166, True, "merit", 6)
    floored = cc.licensing_score((LC("a", 1, 10000), LC("b", 2, 0)), 3333)
    assert (floored.weighted_score_bp, floored.passed, floored.band) == (3333, True, "pass")

def test_licensing_mandatory_failure_overrides_high_score() -> None:
    criteria = (LC("safeguarding", 1, 4000, True, 5000), LC("facilities", 9, 10000))
    overridden = cc.licensing_score(criteria)
    assert (overridden.weighted_score_bp, overridden.passed, overridden.band) == \
        (9400, False, "fail")
    assert overridden.mandatory_failures == ("safeguarding",)
    two_failures = cc.licensing_score((LC("beta", 1, 1000, True), LC("alpha", 1, 2000, True),
                                       LC("gamma", 8, 10000)))
    assert two_failures.mandatory_failures == ("beta", "alpha")
    assert two_failures.passed is False

def test_licensing_mandatory_exact_mark_and_non_mandatory_mark_ignored() -> None:
    exact = cc.licensing_score((LC("safeguarding", 1, 5000, True, 5000), LC("finance", 1, 9000)))
    assert (exact.weighted_score_bp, exact.passed, exact.mandatory_failures) == (7000, True, ())
    ignored = cc.licensing_score((LC("social", 1, 100, False, 9999), LC("finance", 1, 10000)), 5000)
    assert (ignored.weighted_score_bp, ignored.passed) == (5050, True)

RP, CV = cc.document_renewal_plan, cc.clearance_verdict
CG, OG, LS = cc.coverage_gaps, cc.official_gate, cc.licensing_score

def test_compliance_calendar_refusals() -> None:
    with refusal_batch("compliance_calendar_refusals") as case:
        case('blank_document_owner', lambda: RP('   ', TODAY, TODAY))
        case('invalid_competition_tier', lambda: CV(5, (), MATCH))
        case('blank_restriction', lambda: CV(3, (), MATCH, frozenset({' '})))
        case('unknown_clearance_kind', lambda: CV(3, (CR('dental', TODAY, MATCH),), MATCH))
        case('clearance_dates_inverted', lambda: CV(3, (CR('cardiac', MATCH, TODAY),), MATCH))
        case('blank_record_restriction',
             lambda: CV(
                 3,
                 (CR('cardiac', TODAY, date(2027, 1, 1), frozenset({' '})),),
                 MATCH,
             ))
        case('season_inverted', lambda: CG(date(2027, 2, 1), JAN1, ()))
        case('coverage_interval_inverted', lambda: CG(TODAY, MATCH, ((MATCH, TODAY),)))
        case('invalid_official_level', lambda: OG(0, 5, MATCH, TODAY, MATCH))
        case('invalid_required_level', lambda: OG(5, 11, MATCH, TODAY, MATCH))
        case('invalid_assessment_age_limit', lambda: OG(5, 5, MATCH, TODAY, MATCH, 0))
        case('invalid_pass_threshold', lambda: LS((LC('finance', 1, 9000),), 0))
        case('no_licensing_criteria', lambda: LS((), 7000))
        case('blank_criterion_name', lambda: LS((LC(' ', 1, 9000),)))
        case('duplicate_criterion', lambda: LS((LC('finance', 1, 9000), LC(' finance ', 2, 8000))))
        case('invalid_criterion_weight', lambda: LS((LC('finance', 0, 9000),)))
        case('invalid_criterion_score', lambda: LS((LC('finance', 1, 10001),)))
        case('invalid_mandatory_pass_mark', lambda: LS((LC('finance', 1, 9000, True, 0),)))
