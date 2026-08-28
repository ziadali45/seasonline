"""Fan membership: churn board and loyalty points tiers.

Churn value at risk is exact cents; points accrue under caps, place
members by threshold, expire by age and migrate by tier.
"""

from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError, refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = (
    "AccrualLine", "ActivityEntry", "ActivityRate", "BenefitVerdict", "ExpiryReport",
    "LoyaltyTier", "MemberSnapshot", "MembershipBoard", "MembershipLine",
    "MembershipTier", "MigrationLine", "MigrationReport", "PointsAccrual",
    "PointsBucket", "accrue_points", "benefit_eligibility", "expire_points",
    "membership_board", "tier_for_points", "tier_migration",
)


class MembershipTier(NamedTuple):
    """Declared members and churn for one tier."""
    member_tier: str
    member_members: int
    member_churned: int
    member_joined: int
    member_price_cents: int


class MembershipLine(NamedTuple):
    """Churn verdict for one membership tier."""
    member_line_tier: str
    member_line_churn_bp: int
    member_line_value_at_risk_cents: int
    member_line_verdict: str


class MembershipBoard(NamedTuple):
    """All tiers with total value at risk."""
    member_lines: tuple[MembershipLine, ...]
    member_value_at_risk_cents: int
    member_net_change: int


def membership_board(tiers: Sequence[MembershipTier], *,
                     max_churn_bp: int = 1500) -> MembershipBoard:
    """Churn and renewal value at risk per tier."""
    refuse_empty(tiers, "membership_no_tiers", "no membership tiers declared")
    lines: list[MembershipLine] = []
    at_risk = net_change = 0
    for tier in tiers:
        refuse_negative("membership_count_negative", f"tier {tier.member_tier!r}",
                        tier.member_members, tier.member_churned,
                        tier.member_joined, tier.member_price_cents)
        churn_bp = basis_points_of(tier.member_churned, tier.member_members)
        risk = tier.member_churned * tier.member_price_cents
        at_risk += risk
        net_change += tier.member_joined - tier.member_churned
        lines.append(MembershipLine(
            tier.member_tier, churn_bp, risk,
            "high_churn" if churn_bp > max_churn_bp else "stable"))
    lines.sort(key=lambda line: -line.member_line_churn_bp)
    return MembershipBoard(tuple(lines), at_risk, net_change)


class LoyaltyTier(NamedTuple):
    """A points tier: threshold from which its benefits apply."""
    name: str
    minimum_points: int
    benefits: tuple[str, ...] = ()


class ActivityRate(NamedTuple):
    """Points earned per unit of an activity, optionally capped."""
    activity: str
    points_per_unit: int
    cap_points: int | None = None


class ActivityEntry(NamedTuple):
    """Units of one activity a member completed in the period."""
    activity: str
    units: int


class AccrualLine(NamedTuple):
    """One activity accrued, before and after its cap."""
    activity: str
    units: int
    uncapped_points: int
    points: int
    capped: bool


class PointsAccrual(NamedTuple):
    """Every activity accrued, with the member's total."""
    lines: tuple[AccrualLine, ...]
    total_points: int
    capped_activities: tuple[str, ...]


class BenefitVerdict(NamedTuple):
    """Whether a member's points unlock one named benefit."""
    eligible: bool
    member_tier: str
    required_tier: str
    points_shortfall: int


def _check(value: int, low: int, high: int, code: str, label: str) -> None:
    if not low <= value <= high:
        raise RefusalError(code, f"{label} {value} outside {low}..{high}")


def _refuse_if(bad: bool, code: str, message: str) -> None:
    if bad:
        raise RefusalError(code, message)


def _check_tiers(tiers: tuple[LoyaltyTier, ...]) -> None:
    _refuse_if(not tiers, "membership_no_loyalty_tiers", "no tiers declared")
    for tier in tiers:
        _refuse_if(not tier.name.strip(), "membership_tier_name", "empty name")
        _check(tier.minimum_points, 0, 10_000_000, "membership_tier_threshold",
               "minimum_points")
        _refuse_if(any(not b.strip() for b in tier.benefits)
                   or len(set(tier.benefits)) != len(tier.benefits),
                   "membership_benefit", f"bad benefits in {tier.name}")
    _refuse_if(len({t.name for t in tiers}) != len(tiers),
               "membership_duplicate_tier", "tier names repeat")
    _refuse_if(tiers[0].minimum_points != 0, "membership_base_tier",
               "lowest tier starts at zero")
    _refuse_if(any(b.minimum_points <= a.minimum_points
                   for a, b in pairwise(tiers)),
               "membership_tier_thresholds", "thresholds increase")


def accrue_points(rates: tuple[ActivityRate, ...],
                  entries: tuple[ActivityEntry, ...]) -> PointsAccrual:
    """Accrue per activity under caps; lines keep rate order."""
    _refuse_if(not rates, "membership_no_activities", "no rates declared")
    for rate in rates:
        _refuse_if(not rate.activity.strip(), "membership_activity", "empty")
        _check(rate.points_per_unit, 1, 10_000, "membership_points_rate",
               "points_per_unit")
        _check(1 if rate.cap_points is None else rate.cap_points,
               1, 10_000_000, "membership_points_cap", "cap_points")
    _refuse_if(len({r.activity for r in rates}) != len(rates),
               "membership_duplicate_activity", "rates repeat")
    known = {rate.activity for rate in rates}
    units_by_activity: dict[str, int] = {}
    for entry in entries:
        _refuse_if(entry.activity not in known,
                   "membership_unknown_activity", entry.activity)
        _check(entry.units, 0, 100_000, "membership_activity_units", "units")
        _refuse_if(entry.activity in units_by_activity,
                   "membership_duplicate_activity", "entries repeat")
        units_by_activity[entry.activity] = entry.units
    lines: list[AccrualLine] = []
    for rate in rates:
        units = units_by_activity.get(rate.activity, 0)
        uncapped = units * rate.points_per_unit
        points = min(uncapped, rate.cap_points or uncapped)
        lines.append(AccrualLine(rate.activity, units, uncapped, points,
                                 points < uncapped))
    return PointsAccrual(tuple(lines), sum(line.points for line in lines),
                         tuple(line.activity for line in lines if line.capped))


def tier_for_points(tiers: tuple[LoyaltyTier, ...], points: int) -> LoyaltyTier:
    """Highest tier whose threshold the points reach."""
    _check_tiers(tiers)
    _check(points, 0, 10_000_000, "membership_points", "points")
    return max((tier for tier in tiers if points >= tier.minimum_points),
               key=lambda tier: tier.minimum_points)


def benefit_eligibility(tiers: tuple[LoyaltyTier, ...], points: int,
                        benefit: str) -> BenefitVerdict:
    """Check one benefit; the lowest tier offering it sets the bar."""
    _check_tiers(tiers)
    _check(points, 0, 10_000_000, "membership_points", "points")
    _refuse_if(not benefit.strip(), "membership_benefit", "benefit is empty")
    offering = [tier for tier in tiers if benefit in tier.benefits]
    _refuse_if(not offering, "membership_unknown_benefit", benefit)
    required = offering[0]
    return BenefitVerdict(points >= required.minimum_points,
                          tier_for_points(tiers, points).name, required.name,
                          max(0, required.minimum_points - points))


class PointsBucket(NamedTuple):
    age_days: int
    points: int


class ExpiryReport(NamedTuple):
    lines: tuple[tuple[int, int, str], ...]
    expired_points: int
    expiring_points: int
    surviving_points: int


class MemberSnapshot(NamedTuple):
    member_id: str
    previous_points: int
    current_points: int


class MigrationLine(NamedTuple):
    from_tier: str
    to_tier: str
    members: int
    share_bp: int


class MigrationReport(NamedTuple):
    lines: tuple[MigrationLine, ...]
    total_members: int
    upgraded: int
    downgraded: int
    net_points_change: int


def expire_points(buckets: tuple[PointsBucket, ...], *,
                  validity_days: int, warning_days: int) -> ExpiryReport:
    """Expire by age, oldest first; aged exactly validity is expired,
    within warning of it is expiring but still surviving."""
    _check(validity_days, 1, 3_650, "membership_validity", "validity_days")
    _check(warning_days, 0, validity_days, "membership_warning", "warning_days")
    _refuse_if(not buckets, "membership_no_buckets", "no buckets declared")
    for bucket in buckets:
        _check(bucket.age_days, 0, 36_500, "membership_bucket_age", "age_days")
        _check(bucket.points, 0, 10_000_000, "membership_points", "points")
    lines: list[tuple[int, int, str]] = []
    expired = expiring = surviving = 0
    for bucket in sorted(buckets, key=lambda b: -b.age_days):
        status = ("expired" if bucket.age_days >= validity_days else "expiring"
                  if bucket.age_days >= validity_days - warning_days else "valid")
        expired += bucket.points if status == "expired" else 0
        expiring += bucket.points if status == "expiring" else 0
        surviving += bucket.points if status != "expired" else 0
        lines.append((bucket.age_days, bucket.points, status))
    return ExpiryReport(tuple(lines), expired, expiring, surviving)


def tier_migration(tiers: tuple[LoyaltyTier, ...],
                   members: tuple[MemberSnapshot, ...]) -> MigrationReport:
    """Report tier movement; only movements that happened, ordered
    by from-tier then to-tier, shares floored basis points."""
    _check_tiers(tiers)
    _refuse_if(not members, "membership_no_members", "no members declared")
    _refuse_if(len({m.member_id for m in members}) != len(members),
               "membership_duplicate_member", "member ids repeat")
    rank = {tier.name: index for index, tier in enumerate(tiers)}
    counts: dict[tuple[str, str], int] = {}
    upgraded = downgraded = net_change = 0
    for member in members:
        _refuse_if(not member.member_id.strip(), "membership_member", "empty id")
        before = tier_for_points(tiers, member.previous_points).name
        after = tier_for_points(tiers, member.current_points).name
        counts[before, after] = counts.get((before, after), 0) + 1
        net_change += member.current_points - member.previous_points
        upgraded += rank[after] > rank[before]
        downgraded += rank[after] < rank[before]
    ordered = sorted(counts.items(),
                     key=lambda item: (rank[item[0][0]], rank[item[0][1]]))
    lines = tuple(MigrationLine(b, a, n, n * 10_000 // len(members))
                  for (b, a), n in ordered)
    return MigrationReport(lines, len(members), upgraded, downgraded, net_change)
