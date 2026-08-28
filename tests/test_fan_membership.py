"""Fan membership: churn board, points tiers, expiry, migration."""

from collections.abc import Callable

import pytest

from seasonline.errors import RefusalError
from seasonline.fan_membership import (
    ActivityEntry,
    ActivityRate,
    LoyaltyTier,
    MembershipTier,
    MemberSnapshot,
    PointsBucket,
    accrue_points,
    benefit_eligibility,
    expire_points,
    membership_board,
    tier_for_points,
    tier_migration,
)
from tests.factories import refusal_batch


def test_membership_churn_and_value_at_risk() -> None:
    board = membership_board((
        MembershipTier("standard", 10000, 800, 1200, 5000),
        MembershipTier("premium", 2000, 500, 300, 20000),
        MembershipTier("junior", 5000, 250, 600, 1500),
    ))
    by_tier = {line.member_line_tier: line for line in board.member_lines}
    assert by_tier["standard"].member_line_churn_bp == 800
    assert by_tier["standard"].member_line_verdict == "stable"
    assert by_tier["premium"].member_line_churn_bp == 2500
    assert by_tier["premium"].member_line_verdict == "high_churn"
    assert by_tier["premium"].member_line_value_at_risk_cents == 10000000
    assert board.member_value_at_risk_cents == 14375000
    assert board.member_net_change == 550


def test_membership_refusals() -> None:
    with refusal_batch("membership_refusals") as case:
        case("membership_no_tiers", lambda: membership_board([]))
        case("membership_count_negative",
         lambda: membership_board([MembershipTier("standard", -1, 0, 0, 1)]))


TIERS = (
    LoyaltyTier("bronze", 0, ("newsletter",)),
    LoyaltyTier("silver", 1_000, ("priority_booking",)),
    LoyaltyTier("gold", 3_000, ("lounge", "priority_booking")),
    LoyaltyTier("platinum", 7_500, ("concierge",)),
)
RATES = (
    ActivityRate("match_attendance", 120, 2_400),
    ActivityRate("merchandise", 2),
    ActivityRate("volunteering", 300, 900),
)


def test_points_accrual_applies_caps_per_activity() -> None:
    accrual = accrue_points(RATES, (
        ActivityEntry("volunteering", 4),
        ActivityEntry("match_attendance", 10),
        ActivityEntry("merchandise", 250),
    ))
    assert [(line.activity, line.units, line.uncapped_points, line.points,
             line.capped) for line in accrual.lines] == [
        ("match_attendance", 10, 1_200, 1_200, False),
        ("merchandise", 250, 500, 500, False),
        ("volunteering", 4, 1_200, 900, True)]
    assert accrual.total_points == 2_600
    assert accrual.capped_activities == ("volunteering",)
    idle = accrue_points(RATES, ())
    assert idle.total_points == 0
    assert [line.points for line in idle.lines] == [0, 0, 0]
    exact = accrue_points(RATES, (ActivityEntry("match_attendance", 20),))
    assert exact.lines[0].points == 2_400
    assert exact.lines[0].capped is False


def test_tier_thresholds_at_boundaries() -> None:
    points = (0, 999, 1_000, 2_999, 3_000, 7_499, 7_500, 99_999)
    assert [tier_for_points(TIERS, value).name for value in points] == [
        "bronze", "bronze", "silver", "silver",
        "gold", "gold", "platinum", "platinum"]


def test_benefit_eligibility_names_required_tier() -> None:
    lounge = benefit_eligibility(TIERS, 2_600, "lounge")
    assert (lounge.eligible, lounge.member_tier, lounge.required_tier,
            lounge.points_shortfall) == (False, "silver", "gold", 400)
    priority = benefit_eligibility(TIERS, 2_600, "priority_booking")
    assert (priority.eligible, priority.required_tier,
            priority.points_shortfall) == (True, "silver", 0)
    assert benefit_eligibility(TIERS, 0, "newsletter").eligible is True
    assert benefit_eligibility(TIERS, 7_500, "concierge").eligible is True


@pytest.mark.parametrize(("call", "code"), [
    (lambda: accrue_points((), ()), "membership_no_activities"),
    (lambda: accrue_points((ActivityRate(" ", 1),), ()), "membership_activity"),
    (lambda: accrue_points((ActivityRate("match", 0),), ()), "membership_points_rate"),
    (lambda: accrue_points((ActivityRate("match", 1, 0),), ()), "membership_points_cap"),
    (lambda: accrue_points(RATES + RATES[:1], ()), "membership_duplicate_activity"),
    (lambda: accrue_points(RATES, (ActivityEntry("away_trip", 1),)), "membership_unknown_activity"),
    (lambda: accrue_points(RATES, (ActivityEntry("merchandise", -1),)),
     "membership_activity_units"),
    (lambda: accrue_points(RATES, (ActivityEntry("merchandise", 1),
                                   ActivityEntry("merchandise", 2))),
     "membership_duplicate_activity"),
    (lambda: tier_for_points((), 0), "membership_no_loyalty_tiers"),
    (lambda: tier_for_points((LoyaltyTier("silver", 100),), 0), "membership_base_tier"),
    (lambda: tier_for_points((LoyaltyTier("bronze", 0),
                              LoyaltyTier("silver", 0)), 0),
     "membership_tier_thresholds"),
    (lambda: tier_for_points(TIERS + TIERS[:1], 0), "membership_duplicate_tier"),
    (lambda: tier_for_points(TIERS, -1), "membership_points"),
    (lambda: benefit_eligibility(TIERS, 0, " "), "membership_benefit"),
    (lambda: benefit_eligibility(TIERS, 0, "helipad"), "membership_unknown_benefit"),
])
def test_points_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code


def test_points_expiry_by_age_buckets() -> None:
    report = expire_points((
        PointsBucket(0, 50), PointsBucket(400, 500), PointsBucket(334, 400),
        PointsBucket(365, 200), PointsBucket(335, 100), PointsBucket(364, 300),
    ), validity_days=365, warning_days=30)
    assert report.lines == (
        (400, 500, "expired"), (365, 200, "expired"),
        (364, 300, "expiring"), (335, 100, "expiring"),
        (334, 400, "valid"), (0, 50, "valid"))
    assert (report.expired_points, report.expiring_points,
            report.surviving_points) == (700, 400, 850)


def test_tier_migration_report_for_member_base() -> None:
    report = tier_migration(TIERS, (
        MemberSnapshot("m1", 500, 1_500), MemberSnapshot("m2", 3_500, 3_200),
        MemberSnapshot("m3", 8_000, 2_000), MemberSnapshot("m4", 100, 900),
        MemberSnapshot("m5", 900, 3_500), MemberSnapshot("m6", 1_500, 1_600),
    ))
    assert [(line.from_tier, line.to_tier, line.members, line.share_bp)
            for line in report.lines] == [
        ("bronze", "bronze", 1, 1_666), ("bronze", "silver", 1, 1_666),
        ("bronze", "gold", 1, 1_666), ("silver", "silver", 1, 1_666),
        ("gold", "gold", 1, 1_666), ("platinum", "silver", 1, 1_666)]
    assert (report.total_members, report.upgraded, report.downgraded,
            report.net_points_change) == (6, 2, 1, -1_800)
    assert report.total_members - report.upgraded - report.downgraded == 3


@pytest.mark.parametrize(("call", "code"), [
    (lambda: expire_points((), validity_days=365, warning_days=30), "membership_no_buckets"),
    (lambda: expire_points((PointsBucket(0, 1),), validity_days=0,
                           warning_days=0), "membership_validity"),
    (lambda: expire_points((PointsBucket(0, 1),), validity_days=30,
                           warning_days=31), "membership_warning"),
    (lambda: expire_points((PointsBucket(-1, 1),), validity_days=30,
                           warning_days=0), "membership_bucket_age"),
    (lambda: expire_points((PointsBucket(0, -1),), validity_days=30,
                           warning_days=0), "membership_points"),
    (lambda: tier_migration(TIERS, ()), "membership_no_members"),
    (lambda: tier_migration(TIERS, (MemberSnapshot("m1", 0, 0),
                                    MemberSnapshot("m1", 0, 0))),
     "membership_duplicate_member"),
    (lambda: tier_migration(TIERS, (MemberSnapshot(" ", 0, 0),)), "membership_member"),
    (lambda: tier_migration(TIERS, (MemberSnapshot("m1", -1, 0),)), "membership_points"),
])
def test_expiry_migration_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
