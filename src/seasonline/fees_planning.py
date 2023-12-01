"""Fee plans: instalments, late fees, waivers and team forecasting.

All money is exact integer cents and every split goes through
:mod:`seasonline.money`, so parts always sum to the whole.  Dates are
supplied by the caller (no wall clock).  Anything that would need a
silent clamp is a typed refusal instead.  The refusal helpers live
here; ``fees_allocation`` imports them rather than copying them.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import require_input
from seasonline.money import percent_cents, split_cents


class Instalment(NamedTuple):
    """One scheduled payment; numbers run from 1 in due-date order."""

    instalment_number: int
    due_date: date
    amount_cents: int

class LateFee(NamedTuple):
    """A computed late fee with the tier that produced it."""

    fee_cents: int
    applied_basis_points: int
    capped: bool
    flat_fee_cents: int

class WaiverResult(NamedTuple):
    """Percentage waiver (capped) then flat scholarship, applied in order."""

    waiver_cents: int
    scholarship_applied_cents: int
    payable_cents: int
    waiver_capped: bool

class FeeForecast(NamedTuple):
    """Team fee total with sibling discounts and its instalment split."""

    gross_cents: int
    sibling_discount_cents: int
    fixed_fee_cents: int
    forecast_total_cents: int
    per_instalment_cents: tuple[int, ...]

def _fee_refuse(condition: bool, code: str, message: str) -> None:
    require_input(not condition, code, message)

def _non_negative(value: int, code: str, label: str) -> None:
    _fee_refuse(value < 0, code, f"{label} must not be negative, got {value}")

def _add_months(anchor: date, months: int) -> date:
    """Add months keeping the anchor day, clamped only inside short months.

    Anchoring (31 Jan -> 28 Feb -> 31 Mar) stops a month-end plan from
    drifting earlier every month, which chained addition would cause.
    """
    month_index = anchor.year * 12 + (anchor.month - 1) + months
    year, month = divmod(month_index, 12)
    day = min(anchor.day, calendar.monthrange(year, month + 1)[1])
    return date(year, month + 1, day)

def instalment_plan(total_cents: int, count: int, first_due: date, *,
                    cadence: str = "monthly",
                    first_uplift_cents: int = 0) -> tuple[Instalment, ...]:
    """Split a fee into dated instalments summing exactly to the total.

    ``first_uplift_cents`` loads extra onto the first instalment (a
    deposit-style start); the remainder is split exactly across the rest,
    earliest shares taking remainder cents via :func:`split_cents`.
    Monthly plans anchor on the first due day; weekly plans step 7 days.
    """
    _fee_refuse(total_cents <= 0, "plan_total", "plan total must be positive cents")
    _fee_refuse(not 1 <= count <= 60, "plan_count", "instalment count must lie in 1..60")
    _fee_refuse(cadence not in ("monthly", "weekly"), "plan_cadence",
            f"cadence must be monthly or weekly, got {cadence!r}")
    _non_negative(first_uplift_cents, "plan_uplift", "first uplift")
    base_first = split_cents(total_cents, count)[0]
    _fee_refuse(count > 1 and base_first + first_uplift_cents >= total_cents,
            "plan_uplift_too_large", "uplift would leave nothing for later instalments")
    _fee_refuse(count == 1 and first_uplift_cents > 0, "plan_uplift_single",
            "a single instalment cannot carry an uplift")
    if count == 1:
        amounts = [total_cents]
    elif first_uplift_cents:
        first_amount = base_first + first_uplift_cents
        amounts = [first_amount, *split_cents(total_cents - first_amount, count - 1)]
    if count > 1 and not first_uplift_cents:
        amounts = split_cents(total_cents, count)
    dues = [_add_months(first_due, i) if cadence == "monthly"
            else first_due + timedelta(days=7 * i) for i in range(count)]
    return tuple(Instalment(i + 1, dues[i], amounts[i]) for i in range(count))

def late_fee(principal_cents: int, days_overdue: int, *,
             tiers: Sequence[tuple[int, int]],
             cap_cents: int | None = None, flat_fee_cents: int = 0) -> LateFee:
    """Tiered late fee: highest tier whose day threshold is reached applies.

    ``tiers`` are ``(min_days_overdue, basis_points)`` with strictly
    increasing thresholds.  The flat fee is charged once anything is
    overdue, even below the first percentage tier; the cap then bounds
    flat plus percentage together, and ``capped`` says whether it bit.
    Percentage uses :func:`percent_cents`, floored toward zero.
    """
    _non_negative(principal_cents, "late_principal", "principal")
    _non_negative(days_overdue, "late_days", "days overdue")
    _non_negative(flat_fee_cents, "late_flat", "flat fee")
    _fee_refuse(cap_cents is not None and cap_cents < 0, "late_cap", "cap must not be negative")
    thresholds = [threshold for threshold, _ in tiers]
    _fee_refuse(thresholds != sorted(set(thresholds)) or any(t < 1 for t in thresholds),
            "late_tiers", "tier thresholds must strictly increase from at least 1 day")
    _fee_refuse(any(not 0 <= bp <= 10_000 for _, bp in tiers), "late_tier_bp",
            "tier basis points must lie in 0..10000")
    if days_overdue == 0:
        return LateFee(0, 0, False, 0)
    applied = max((bp for threshold, bp in tiers if days_overdue >= threshold), default=0)
    uncapped = flat_fee_cents + percent_cents(principal_cents, applied)
    if cap_cents is not None and uncapped > cap_cents:
        return LateFee(cap_cents, applied, True, flat_fee_cents)
    return LateFee(uncapped, applied, False, flat_fee_cents)

def waiver_application(fee_cents: int, waiver_basis_points: int, *,
                       cap_cents: int | None = None,
                       scholarship_cents: int = 0) -> WaiverResult:
    """Apply a percentage waiver (optionally capped), then a scholarship.

    The waiver percentage floors via :func:`percent_cents`; the cap
    bounds the waiver itself, not the final payable.  A scholarship
    larger than what remains is refused instead of clamped, because the
    excess is money the club would owe back and must be decided openly.
    """
    _non_negative(fee_cents, "waiver_fee", "fee")
    _fee_refuse(not 0 <= waiver_basis_points <= 10_000, "waiver_bp",
            "waiver basis points must lie in 0..10000")
    _fee_refuse(cap_cents is not None and cap_cents < 0, "waiver_cap", "cap must not be negative")
    _non_negative(scholarship_cents, "waiver_scholarship", "scholarship")
    raw_waiver = percent_cents(fee_cents, waiver_basis_points)
    waiver = min(raw_waiver, cap_cents) if cap_cents is not None else raw_waiver
    remaining_after_waiver = fee_cents - waiver
    _fee_refuse(scholarship_cents > remaining_after_waiver, "waiver_over_applied",
            "scholarship exceeds the fee remaining after the waiver")
    return WaiverResult(waiver, scholarship_cents,
                        remaining_after_waiver - scholarship_cents,
                        cap_cents is not None and raw_waiver > cap_cents)

def team_fee_forecast(roster_size: int, per_player_cents: int, *,
                      sibling_groups: Sequence[int] = (),
                      sibling_discount_basis_points: int = 0,
                      fixed_fee_cents: int = 0,
                      instalments: int = 1) -> FeeForecast:
    """Forecast a team's fee income from roster size and sibling discounts.

    In each sibling group the first player pays full price and every
    further sibling is discounted by the given basis points (floored per
    player via :func:`percent_cents`, so the discount total is exact).
    A fixed team fee is added undiscounted, then the total is split into
    the requested number of instalments with exact remainder cents.
    """
    _fee_refuse(roster_size < 1, "forecast_roster", "roster size must be at least one")
    _non_negative(per_player_cents, "forecast_per_player", "per-player fee")
    _non_negative(fixed_fee_cents, "forecast_fixed", "fixed team fee")
    _fee_refuse(not 0 <= sibling_discount_basis_points <= 10_000, "forecast_discount_bp",
            "sibling discount basis points must lie in 0..10000")
    _fee_refuse(any(size < 2 for size in sibling_groups), "forecast_sibling_group",
            "a sibling group has at least two players")
    _fee_refuse(sum(sibling_groups) > roster_size, "forecast_siblings_exceed_roster",
            "sibling groups cannot cover more players than the roster")
    _fee_refuse(not 1 <= instalments <= 60, "forecast_instalments",
            "instalments must lie in 1..60")
    discounted_players = sum(size - 1 for size in sibling_groups)
    per_player_discount = percent_cents(per_player_cents, sibling_discount_basis_points)
    discount_total = discounted_players * per_player_discount
    gross = roster_size * per_player_cents
    total = gross - discount_total + fixed_fee_cents
    return FeeForecast(gross, discount_total, fixed_fee_cents, total,
                       tuple(split_cents(total, instalments)))
