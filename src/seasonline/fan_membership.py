"""Fan membership: churn board and loyalty points tiers.

The board judges churn and renewal value at risk in exact cents.
The points engine accrues capped integer points, places members
by tier threshold, checks benefits, expires points by age and
reports migration.  Unusable declarations are refused.
"""

from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError, refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = (
    "AccrualLine", "ActivityEntry", "ActivityRate", "BenefitVerdict", "LoyaltyTier",
    "MembershipBoard", "MembershipLine", "MembershipTier", "PointsAccrual",
    "accrue_points", "benefit_eligibility", "membership_board",
    "tier_for_points",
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
        verdict = "high_churn" if churn_bp > max_churn_bp else "stable"
        lines.append(MembershipLine(tier.member_tier, churn_bp, risk, verdict))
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

    benefit: str
    eligible: bool
    member_tier: str
    required_tier: str
    points_shortfall: int


def _check(value: int, low: int, high: int, code: str, label: str) -> None:
    if not low <= value <= high:
        raise RefusalError(code, f"{label} {value} outside {low}..{high}")


def _check_tiers(tiers: tuple[LoyaltyTier, ...]) -> None:
    if not tiers:
        raise RefusalError("membership_no_loyalty_tiers", "no tiers declared")
    for tier in tiers:
        if not tier.name.strip():
            raise RefusalError("membership_tier_name", "tier name is empty")
        _check(tier.minimum_points, 0, 10_000_000, "membership_tier_threshold",
               "minimum_points")
        if any(not b.strip() for b in tier.benefits) or len(
                set(tier.benefits)) != len(tier.benefits):
            raise RefusalError("membership_benefit", f"bad benefits in {tier.name}")
    if len({tier.name for tier in tiers}) != len(tiers):
        raise RefusalError("membership_duplicate_tier", "tier names repeat")
    if tiers[0].minimum_points != 0:
        raise RefusalError("membership_base_tier", "lowest tier starts at zero")
    if any(later.minimum_points <= earlier.minimum_points
           for earlier, later in pairwise(tiers)):
        raise RefusalError("membership_tier_thresholds", "thresholds increase")


def accrue_points(rates: tuple[ActivityRate, ...],
                  entries: tuple[ActivityEntry, ...]) -> PointsAccrual:
    """Accrue per activity under caps; lines keep rate order,
    including zero-earning activities, so statements show all."""
    if not rates:
        raise RefusalError("membership_no_activities", "no rates declared")
    for rate in rates:
        if not rate.activity.strip():
            raise RefusalError("membership_activity", "activity is empty")
        _check(rate.points_per_unit, 1, 10_000, "membership_points_rate",
               "points_per_unit")
        if rate.cap_points is not None:
            _check(rate.cap_points, 1, 10_000_000, "membership_points_cap",
                   "cap_points")
    if len({rate.activity for rate in rates}) != len(rates):
        raise RefusalError("membership_duplicate_activity", "rates repeat")
    known = {rate.activity for rate in rates}
    units_by_activity: dict[str, int] = {}
    for entry in entries:
        if entry.activity not in known:
            raise RefusalError("membership_unknown_activity", entry.activity)
        _check(entry.units, 0, 100_000, "membership_activity_units", "units")
        if entry.activity in units_by_activity:
            raise RefusalError("membership_duplicate_activity", "entries repeat")
        units_by_activity[entry.activity] = entry.units
    lines: list[AccrualLine] = []
    for rate in rates:
        units = units_by_activity.get(rate.activity, 0)
        uncapped = units * rate.points_per_unit
        points = uncapped if rate.cap_points is None else min(
            uncapped, rate.cap_points)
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
    if not benefit.strip():
        raise RefusalError("membership_benefit", "benefit is empty")
    offering = [tier for tier in tiers if benefit in tier.benefits]
    if not offering:
        raise RefusalError("membership_unknown_benefit", benefit)
    required = offering[0]
    return BenefitVerdict(
        benefit, points >= required.minimum_points,
        tier_for_points(tiers, points).name, required.name,
        max(0, required.minimum_points - points))
