"""Pitch care planning from usage, rainfall and temperature.

Every quantity is an exact integer in a named unit -- millimetres
of grass or water, whole degrees Celsius, whole hours of play --
so a plan can be checked by hand.  Grass growth is a declared
temperature-band model with a rainfall adjustment, not a forecast:
the same inputs always give the same schedule.  Mowing is due at
a declared height, irrigation replaces a declared weekly water
need that rainfall already met, aeration follows compaction from
time and traffic, and a pitch rests a declared number of recovery
days after match load, longer when wet or cold.  Inputs outside
their physical ranges are refused, never clamped into range.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "DayAction",
    "PitchPlan",
    "aeration_due",
    "compaction_bp",
    "days_until_mow",
    "growth_mm_per_day",
    "irrigation_mm_7d",
    "projected_height_mm",
    "recovery_days",
    "wear_bp",
)

SUSTAINABLE_USAGE_HOURS_7D = 24
MAX_IRRIGATION_MM_7D = 45


class PitchPlan(NamedTuple):
    """One pitch judged: growth, mowing, water, aeration, rest."""

    growth_mm_per_day: int
    projected_height_7d_mm: int
    mow_in_days: int | None
    irrigation_mm_7d: int
    aeration_due: bool
    compaction_bp: int
    wear_bp: int
    recovery_days: int
    playable: bool


class DayAction(NamedTuple):
    """One scheduled action; ``amount_mm`` is cut or water applied."""

    day_offset: int
    action: str
    amount_mm: int


def _check(value: int, low: int, high: int, code: str, label: str) -> None:
    if not low <= value <= high:
        raise RefusalError(code, f"{label} {value} outside {low}..{high}")


def _check_weather(temperature_c: int, rainfall_mm_per_day: int) -> None:
    _check(temperature_c, -20, 50, "pitch_temperature", "temperature_c")
    _check(rainfall_mm_per_day, 0, 100, "pitch_rainfall", "rainfall_mm_per_day")


def growth_mm_per_day(temperature_c: int, rainfall_mm_per_day: int) -> int:
    """Daily grass growth by temperature band, adjusted for rain.

    Bands: at or below freezing nothing grows; growth rises to a
    5 mm peak at 19..25 C and falls back in heat.  A wet day
    (15 mm or more) adds 1 mm unless dormant; a dry hot day
    (no rain at 26 C or more) loses 1 mm.
    """
    _check_weather(temperature_c, rainfall_mm_per_day)
    if temperature_c <= 0:
        return 0
    if temperature_c <= 5:
        base = 1
    elif temperature_c <= 10:
        base = 2
    elif temperature_c <= 18:
        base = 4
    elif temperature_c <= 25:
        base = 5
    elif temperature_c <= 30:
        base = 3
    else:
        base = 1
    if rainfall_mm_per_day >= 15:
        base += 1
    elif rainfall_mm_per_day == 0 and temperature_c >= 26:
        base -= 1
    return base


def projected_height_mm(current_height_mm: int, days: int, *,
                        temperature_c: int, rainfall_mm_per_day: int) -> int:
    """Height after ``days`` unmown days at the modelled growth."""
    _check(current_height_mm, 5, 120, "pitch_height", "current_height_mm")
    _check(days, 0, 90, "pitch_days", "days")
    growth = growth_mm_per_day(temperature_c, rainfall_mm_per_day)
    return current_height_mm + days * growth


def days_until_mow(current_height_mm: int, mow_at_mm: int, *,
                   temperature_c: int, rainfall_mm_per_day: int) -> int | None:
    """Days until the sward reaches ``mow_at_mm``; 0 if already there.

    ``None`` when dormant grass below the threshold will not reach
    it at all under the declared weather.
    """
    _check(current_height_mm, 5, 120, "pitch_height", "current_height_mm")
    _check(mow_at_mm, 10, 100, "pitch_mow_at", "mow_at_mm")
    growth = growth_mm_per_day(temperature_c, rainfall_mm_per_day)
    if current_height_mm >= mow_at_mm:
        return 0
    if growth == 0:
        return None
    shortfall = mow_at_mm - current_height_mm
    return -(-shortfall // growth)


def irrigation_mm_7d(rainfall_mm_7d: int, *, temperature_c: int,
                     usage_hours_7d: int) -> int:
    """Water to apply over the next week, in millimetres.

    The declared weekly need is 25 mm, raised by heat and heavy
    traffic, lowered when dormant, and met first by the rain that
    already fell; the result is bounded by the declared maximum
    application and never negative.
    """
    _check(rainfall_mm_7d, 0, 300, "pitch_rainfall", "rainfall_mm_7d")
    _check(temperature_c, -20, 50, "pitch_temperature", "temperature_c")
    _check(usage_hours_7d, 0, 80, "pitch_usage", "usage_hours_7d")
    need = 25
    if temperature_c >= 26:
        need += 10
    elif temperature_c >= 21:
        need += 5
    elif temperature_c <= 5:
        need -= 10
    if usage_hours_7d >= 20:
        need += 5
    return max(0, min(MAX_IRRIGATION_MM_7D, need - rainfall_mm_7d))


def wear_bp(usage_hours_7d: int) -> int:
    """Weekly traffic against the sustainable load, in basis points."""
    _check(usage_hours_7d, 0, 80, "pitch_usage", "usage_hours_7d")
    return min(10_000, usage_hours_7d * 10_000 // SUSTAINABLE_USAGE_HOURS_7D)


def compaction_bp(days_since_aeration: int, usage_hours_since_aeration: int) -> int:
    """Compaction from time and traffic since the last aeration.

    A year without aeration or 600 hours of play each contribute
    the full scale; the two shares add and cap at 10000 bp.
    """
    _check(days_since_aeration, 0, 730, "pitch_aeration_age", "days_since_aeration")
    _check(usage_hours_since_aeration, 0, 2_000,
           "pitch_usage", "usage_hours_since_aeration")
    share = days_since_aeration * 10_000 // 360
    share += usage_hours_since_aeration * 10_000 // 600
    return min(10_000, share)


def aeration_due(days_since_aeration: int, usage_hours_since_aeration: int) -> bool:
    """Due at 7000 bp compaction, 180 days, or 250 hours of play."""
    compacted = compaction_bp(days_since_aeration, usage_hours_since_aeration)
    return (compacted >= 7_000 or days_since_aeration >= 180
            or usage_hours_since_aeration >= 250)


def recovery_days(match_hours: int, *, rainfall_mm_7d: int,
                  temperature_c: int) -> int:
    """Rest days owed after ``match_hours`` of match load.

    One day plus a day per three match hours, extended when the
    surface is wet or growth is stalled by cold or heat.  No match
    load owes no rest however wet the week was.
    """
    _check(match_hours, 0, 16, "pitch_match_hours", "match_hours")
    _check(rainfall_mm_7d, 0, 300, "pitch_rainfall", "rainfall_mm_7d")
    _check(temperature_c, -20, 50, "pitch_temperature", "temperature_c")
    if match_hours == 0:
        return 0
    days = 1 + match_hours // 3
    if rainfall_mm_7d >= 50:
        days += 2
    elif rainfall_mm_7d >= 25:
        days += 1
    if temperature_c <= 5 or temperature_c >= 30:
        days += 1
    return days
