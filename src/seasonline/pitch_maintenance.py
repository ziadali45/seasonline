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
    "days_until_mow",
    "growth_mm_per_day",
    "projected_height_mm",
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
