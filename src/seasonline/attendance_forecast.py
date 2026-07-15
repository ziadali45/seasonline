"""Forecast match attendance from declared basis-point factors.

A base attendance is scaled multiplicatively, in a fixed declared
order, by opponent draw, weather, team form, day of week and ticket
price.  Every factor is an integer basis-point adjustment (0 is
neutral, +1000 is +10%) applied with exact integer arithmetic and
half-up rounding at each step, so the step breakdown reconciles to
the headline number to the person.  Price acts through a declared
elasticity: the percentage price move from the reference price,
times the elasticity, is the demand adjustment.  The forecast is
capped at capacity with the excess named as turned away, and a
confidence band comes from a declared variance, never from a hidden
distribution.  Nothing is clamped silently: a factor that would
drive attendance to zero or below refuses instead.
"""

from __future__ import annotations

from collections.abc import Iterable
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("BatchForecast", "Forecast", "ForecastInput", "ForecastStep",
           "PriceForecast", "capacity_price",
           "forecast_attendance", "forecast_many", "price_factor_bp",
           "price_sensitivity")

#: Monday..Sunday adjustments; Saturday is the peak day.
DEFAULT_DAY_OF_WEEK_BP = (-1_500, -1_200, -800, -400, 200, 800, 400)


class ForecastInput(NamedTuple):
    base_attendance: int
    capacity: int
    price_cents: int
    reference_price_cents: int
    opponent_draw_bp: int = 0
    weather_bp: int = 0
    form_bp: int = 0
    weekday: int = 5
    elasticity_bp: int = -8_000
    variance_bp: int = 1_000


class ForecastStep(NamedTuple):
    """Attendance after one factor, before the capacity cap."""

    name: str
    factor_bp: int
    attendance: int


class Forecast(NamedTuple):
    expected: int
    uncapped: int
    turned_away: int
    low: int
    high: int
    utilisation_bp: int
    price_factor_bp: int
    steps: tuple[ForecastStep, ...]


def _bad(condition: bool, code: str, message: str) -> None:
    if condition:
        raise RefusalError(code, message)


def _trunc_div(numerator: int, denominator: int) -> int:
    """Integer division truncated toward zero (denominator positive)."""
    quotient = abs(numerator) // denominator
    return quotient if numerator >= 0 else -quotient


def _validate(match: ForecastInput, day_of_week_bp: tuple[int, ...]) -> None:
    _bad(match.base_attendance < 0, "attendance_base", "base attendance is negative")
    _bad(match.capacity <= 0, "attendance_capacity", "capacity must be positive")
    _bad(match.price_cents <= 0 or match.reference_price_cents <= 0,
         "attendance_price", "prices must be positive")
    for label, value in (("opponent draw", match.opponent_draw_bp),
                         ("weather", match.weather_bp), ("form", match.form_bp)):
        _bad(not -9_000 <= value <= 30_000, "attendance_factor",
             f"{label} adjustment outside -9000..30000 bp")
    _bad(not 0 <= match.weekday <= 6, "attendance_weekday", "weekday outside 0..6")
    _bad(not -30_000 <= match.elasticity_bp <= 0, "attendance_elasticity",
         "elasticity outside -30000..0 bp")
    _bad(not 0 <= match.variance_bp <= 10_000, "attendance_variance",
         "variance outside 0..10000 bp")
    _bad(len(day_of_week_bp) != 7, "attendance_day_table",
         "day-of-week table needs 7 entries, Monday first")
    _bad(any(not -9_000 <= value <= 30_000 for value in day_of_week_bp),
         "attendance_day_table", "day-of-week adjustment outside -9000..30000 bp")


def price_factor_bp(match: ForecastInput) -> int:
    """Demand factor from price alone, in basis points of base.

    The price move from the reference is truncated toward zero in
    basis points, then scaled by elasticity, also truncated, so a
    10% rise at -8000 bp elasticity gives exactly 9200.
    """
    _validate(match, DEFAULT_DAY_OF_WEEK_BP)
    change_bp = _trunc_div((match.price_cents - match.reference_price_cents)
                           * 10_000, match.reference_price_cents)
    factor = 10_000 + _trunc_div(match.elasticity_bp * change_bp, 10_000)
    _bad(factor <= 0, "attendance_price_factor",
         "price and elasticity drive demand to zero")
    return factor


def _apply(attendance: int, factor_bp: int) -> int:
    """Scale attendance by a factor, rounded half-up to a person."""
    return (attendance * factor_bp + 5_000) // 10_000


def forecast_attendance(
        match: ForecastInput, *,
        day_of_week_bp: tuple[int, ...] = DEFAULT_DAY_OF_WEEK_BP) -> Forecast:
    """Forecast one match; steps reconcile exactly to ``uncapped``."""
    _validate(match, day_of_week_bp)
    factors = (("opponent_draw", 10_000 + match.opponent_draw_bp),
               ("weather", 10_000 + match.weather_bp),
               ("form", 10_000 + match.form_bp),
               ("day_of_week", 10_000 + day_of_week_bp[match.weekday]),
               ("price", price_factor_bp(match)))
    attendance = match.base_attendance
    steps = []
    for name, factor in factors:
        attendance = _apply(attendance, factor)
        steps.append(ForecastStep(name, factor, attendance))
    expected = min(attendance, match.capacity)
    low = expected * (10_000 - match.variance_bp) // 10_000
    high = -(-expected * (10_000 + match.variance_bp) // 10_000)
    return Forecast(expected, attendance, attendance - expected, low,
                    min(high, match.capacity),
                    expected * 10_000 // match.capacity,
                    factors[-1][1], tuple(steps))


class BatchForecast(NamedTuple):
    forecasts: tuple[Forecast, ...]
    total_expected: int
    total_capacity: int
    total_turned_away: int
    average_utilisation_bp: int
    peak_expected: int
    sellouts: int


def forecast_many(
        matches: Iterable[ForecastInput], *,
        day_of_week_bp: tuple[int, ...] = DEFAULT_DAY_OF_WEEK_BP,
        ) -> BatchForecast:
    """Forecast a run of matches and total it exactly.

    Average utilisation is total expected over total capacity,
    floored, not an average of per-match percentages, so a small
    ground cannot outweigh a large one.
    """
    declared = tuple(matches)
    _bad(not declared, "attendance_no_matches", "no matches declared")
    forecasts = tuple(forecast_attendance(match, day_of_week_bp=day_of_week_bp)
                      for match in declared)
    total_expected = sum(forecast.expected for forecast in forecasts)
    total_capacity = sum(match.capacity for match in declared)
    return BatchForecast(
        forecasts, total_expected, total_capacity,
        sum(forecast.turned_away for forecast in forecasts),
        total_expected * 10_000 // total_capacity,
        max(forecast.expected for forecast in forecasts),
        sum(forecast.expected == match.capacity
            for forecast, match in zip(forecasts, declared, strict=True)))


class PriceForecast(NamedTuple):
    price_cents: int
    expected: int
    uncapped: int
    revenue_cents: int


def price_sensitivity(
        match: ForecastInput, prices_cents: tuple[int, ...], *,
        day_of_week_bp: tuple[int, ...] = DEFAULT_DAY_OF_WEEK_BP,
        ) -> tuple[PriceForecast, ...]:
    """Forecast the same match at each declared price, ladder rising.

    Revenue is expected (capacity-capped) attendance times price in
    exact cents; turned-away demand earns nothing.
    """
    _bad(not prices_cents, "attendance_no_prices", "no prices declared")
    _bad(any(later <= earlier for earlier, later in pairwise(prices_cents)),
         "attendance_price_order", "prices must rise strictly")
    rows = []
    for price in prices_cents:
        forecast = forecast_attendance(match._replace(price_cents=price),
                                       day_of_week_bp=day_of_week_bp)
        rows.append(PriceForecast(price, forecast.expected, forecast.uncapped,
                                  forecast.expected * price))
    return tuple(rows)


def capacity_price(
        match: ForecastInput, *, low_price_cents: int, high_price_cents: int,
        day_of_week_bp: tuple[int, ...] = DEFAULT_DAY_OF_WEEK_BP) -> int:
    """Lowest price in the declared range that fits demand in capacity.

    Demand falls as price rises (elasticity is negative), so the
    boundary is found by exact integer bisection on uncapped
    attendance.  Refuses when even the high price leaves demand
    above capacity; returns the low price when it already fits.
    """
    _bad(low_price_cents <= 0 or high_price_cents < low_price_cents,
         "attendance_price_range", "price range must rise from a positive low")
    _bad(match.elasticity_bp == 0, "attendance_elasticity",
         "zero elasticity cannot price demand into capacity")

    def uncapped(price: int) -> int:
        return forecast_attendance(match._replace(price_cents=price),
                                   day_of_week_bp=day_of_week_bp).uncapped

    if uncapped(low_price_cents) <= match.capacity:
        return low_price_cents
    _bad(uncapped(high_price_cents) > match.capacity, "attendance_capacity_price",
         "even the high price leaves demand above capacity")
    low, high = low_price_cents, high_price_cents
    while high - low > 1:
        middle = (low + high) // 2
        if uncapped(middle) <= match.capacity:
            high = middle
        else:
            low = middle
    return high
