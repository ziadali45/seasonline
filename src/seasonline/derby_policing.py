"""Matchday policing and stewarding plan for a derby fixture.

A zone's risk rating fixes its steward ratio and, for away zones,
the segregation buffer withheld from sale.  Police grading
combines crowd with history points; scarce stewards go to the
highest-risk zones first.  Money is cents, rates basis points.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import RefusalError
from seasonline.money import basis_points_of

__all__ = ("DerbyPlan", "DerbyTopup", "DerbyZone", "DerbyZoneLine",
           "derby_policing_plan", "derby_policing_topup")

# Risk bands, highest first: minimum rating, name, occupants per
# steward, segregation buffer bp of capacity.  One table owns both
# ratios so a band change cannot update one without the other.
_RISK_BANDS = ((90, "severe", 75, 1000), (75, "high", 100, 750),
               (50, "elevated", 150, 500), (25, "moderate", 200, 300),
               (0, "low", 250, 200))

# Police bands: minimum score, category, crowd per officer, floor.
# A large crowd alone never reaches A without some history.
_POLICE_BANDS = ((55, "A", 250, 48), (30, "B", 400, 24), (0, "C", 750, 8))

# Crowd points by expected crowd, highest first.
_CROWD_POINTS = ((35000, 40), (20000, 30), (10000, 20), (5000, 10), (0, 0))

_MIN_STEWARDS, _MAX_HISTORY = 2, 60


class DerbyZone(NamedTuple):
    """One stand or zone as declared for the fixture."""

    zone_name: str
    zone_capacity: int
    zone_expected: int
    zone_risk_rating: int
    zone_away: bool


class DerbyZoneLine(NamedTuple):
    """Stewarding and segregation outcome for one zone."""

    line_zone: str
    line_band: str
    line_buffer_seats: int
    line_sellable_seats: int
    line_expected: int
    line_stewards_needed: int
    line_stewards_allocated: int
    line_steward_shortfall: int
    line_verdict: str


class DerbyPlan(NamedTuple):
    """Whole-ground deployment plan with named shortfalls."""

    plan_category: str
    plan_category_score: int
    plan_total_capacity: int
    plan_buffer_seats: int
    plan_sellable_seats: int
    plan_expected_crowd: int
    plan_occupancy_bp: int
    plan_stewards_needed: int
    plan_steward_shortfall: int
    plan_short_zones: tuple[str, ...]
    plan_police_needed: int
    plan_police_shortfall: int
    plan_steward_cost_cents: int
    plan_police_cost_cents: int
    plan_deployment_cost_cents: int
    plan_verdict: str
    plan_lines: tuple[DerbyZoneLine, ...]


def _refuse(bad: bool, code: str, message: str) -> None:
    if bad:
        raise RefusalError(code, message)


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def _band(risk_rating: int) -> tuple[str, int, int]:
    for minimum, name, per_steward, buffer_bp in _RISK_BANDS:
        if risk_rating >= minimum:
            return name, per_steward, buffer_bp
    raise RefusalError("derby_risk_out_of_range", "risk rating below zero")


def _validate_zones(zones: Sequence[DerbyZone]) -> None:
    _refuse(not zones, "derby_no_zones", "no zones declared")
    seen: set[str] = set()
    for zone in zones:
        _refuse(not zone.zone_name.strip(), "derby_zone_name_blank", "blank zone name")
        _refuse(zone.zone_name in seen, "derby_zone_duplicate",
                f"zone {zone.zone_name!r} declared twice")
        seen.add(zone.zone_name)
        _refuse(zone.zone_capacity <= 0, "derby_zone_capacity_not_positive",
                f"zone {zone.zone_name!r} capacity must be positive")
        _refuse(zone.zone_expected < 0, "derby_zone_expected_negative",
                f"zone {zone.zone_name!r} expected occupants is negative")
        _refuse(not 0 <= zone.zone_risk_rating <= 100,
                "derby_risk_out_of_range",
                f"zone {zone.zone_name!r} risk rating must lie in 0..100")


def _zone_figures(zone: DerbyZone) -> tuple[str, int, int, int]:
    """Band, buffer seats, sellable seats and stewards needed."""
    band, per_steward, buffer_bp = _band(zone.zone_risk_rating)
    buffer = (_ceil_div(zone.zone_capacity * buffer_bp, 10000)
              if zone.zone_away else 0)
    sellable = zone.zone_capacity - buffer
    _refuse(zone.zone_expected > sellable,
            "derby_zone_expected_over_sellable",
            f"zone {zone.zone_name!r} expects {zone.zone_expected} "
            f"but only {sellable} seats are sellable")
    needed = 0
    if zone.zone_expected:
        needed = max(_MIN_STEWARDS,
                     _ceil_div(zone.zone_expected, per_steward))
    return band, buffer, sellable, needed


def _police_category(expected_crowd: int,
                     history_points: int) -> tuple[str, int, int]:
    crowd_points = next(points for threshold, points in _CROWD_POINTS
                        if expected_crowd >= threshold)
    score = crowd_points + history_points
    for minimum, category, per_officer, floor in _POLICE_BANDS:
        if score >= minimum:
            officers = max(floor, _ceil_div(expected_crowd, per_officer))
            return category, score, officers
    raise RefusalError("derby_history_out_of_range", "history points below zero")


def derby_policing_plan(
    zones: Sequence[DerbyZone],
    *,
    expected_crowd: int,
    history_points: int,
    stewards_available: int,
    police_available: int,
    steward_cost_cents: int,
    police_cost_cents: int,
) -> DerbyPlan:
    """Deployment plan: ratios, category, buffers, cost, shortfalls.

    Allocation is highest-risk first (ties: larger crowd, then
    name); the declared crowd must equal the zone sum, so the
    category is never graded on a different crowd than stewarded.
    """
    _validate_zones(zones)
    _refuse(expected_crowd <= 0, "derby_crowd_not_positive", "crowd not positive")
    _refuse(not 0 <= history_points <= _MAX_HISTORY,
            "derby_history_out_of_range",
            f"history points must lie in 0..{_MAX_HISTORY}")
    _refuse(stewards_available < 0 or police_available < 0,
            "derby_available_negative", "available heads negative")
    _refuse(steward_cost_cents < 0 or police_cost_cents < 0,
            "derby_cost_negative", "deployment costs negative")
    declared = sum(zone.zone_expected for zone in zones)
    _refuse(declared != expected_crowd, "derby_crowd_mismatch",
            f"zones expect {declared} but crowd is {expected_crowd}")

    figures = {zone.zone_name: _zone_figures(zone) for zone in zones}
    ranked = sorted(zones, key=lambda zone: (-zone.zone_risk_rating,
                                             -zone.zone_expected,
                                             zone.zone_name))
    allocated: dict[str, int] = {}
    remaining = stewards_available
    for zone in ranked:
        grant = min(figures[zone.zone_name][3], remaining)
        allocated[zone.zone_name] = grant
        remaining -= grant

    lines: list[DerbyZoneLine] = []
    for zone in zones:
        band, buffer, sellable, needed = figures[zone.zone_name]
        grant = allocated[zone.zone_name]
        short = needed - grant
        lines.append(DerbyZoneLine(
            zone.zone_name, band, buffer, sellable,
            zone.zone_expected, needed, grant, short,
            "short" if short else "staffed"))
    lines.sort(key=lambda line: (-line.line_steward_shortfall, line.line_zone))

    category, score, officers = _police_category(expected_crowd, history_points)
    stewards_needed = sum(line.line_stewards_needed for line in lines)
    steward_short = sum(line.line_steward_shortfall for line in lines)
    police_short = max(0, officers - police_available)
    steward_cost = stewards_needed * steward_cost_cents
    police_cost = officers * police_cost_cents
    total_cost = steward_cost + police_cost
    sellable_total = sum(line.line_sellable_seats for line in lines)
    verdict = ("both_shortfalls" if steward_short and police_short else
               "steward_shortfall" if steward_short else
               "police_shortfall" if police_short else "ready")
    return DerbyPlan(
        category, score, sum(zone.zone_capacity for zone in zones),
        sum(line.line_buffer_seats for line in lines), sellable_total,
        expected_crowd, basis_points_of(expected_crowd, sellable_total),
        stewards_needed, steward_short,
        tuple(line.line_zone for line in lines if line.line_steward_shortfall),
        officers, police_short, steward_cost, police_cost, total_cost,
        verdict, tuple(lines))


class DerbyTopup(NamedTuple):
    """Effect of offering extra stewards and officers to a plan."""

    topup_category: str
    topup_useful_stewards: int
    topup_useful_police: int
    topup_surplus_stewards: int
    topup_surplus_police: int
    topup_steward_shortfall_after: int
    topup_police_shortfall_after: int
    topup_short_zones_after: tuple[str, ...]
    topup_cost_cents: int
    topup_verdict: str


def derby_policing_topup(
    zones: Sequence[DerbyZone],
    *,
    expected_crowd: int,
    history_points: int,
    stewards_available: int,
    police_available: int,
    extra_stewards: int,
    extra_police: int,
    steward_cost_cents: int,
    police_cost_cents: int,
) -> DerbyTopup:
    """Price extra heads against the plan's named shortfalls.

    Every offered head is paid for, useful or surplus; useful
    heads are capped at the shortfall they close, and the
    after-plan reuses the same allocation to name zones still short.
    """
    _refuse(extra_stewards < 0 or extra_police < 0,
            "derby_topup_negative", "extra heads must not be negative")
    before = derby_policing_plan(
        zones, expected_crowd=expected_crowd, history_points=history_points,
        stewards_available=stewards_available, police_available=police_available,
        steward_cost_cents=steward_cost_cents, police_cost_cents=police_cost_cents)
    after = derby_policing_plan(
        zones, expected_crowd=expected_crowd, history_points=history_points,
        stewards_available=stewards_available + extra_stewards,
        police_available=police_available + extra_police,
        steward_cost_cents=steward_cost_cents, police_cost_cents=police_cost_cents)
    useful_stewards = min(extra_stewards, before.plan_steward_shortfall)
    useful_police = min(extra_police, before.plan_police_shortfall)
    verdict = ("already_ready" if before.plan_verdict == "ready" else
               "gap_closed" if after.plan_verdict == "ready" else "gap_remains")
    return DerbyTopup(
        before.plan_category, useful_stewards, useful_police,
        extra_stewards - useful_stewards, extra_police - useful_police,
        after.plan_steward_shortfall, after.plan_police_shortfall,
        after.plan_short_zones,
        extra_stewards * steward_cost_cents + extra_police * police_cost_cents,
        verdict)
