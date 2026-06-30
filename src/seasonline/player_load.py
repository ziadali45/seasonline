"""Player load monitoring: acute-to-chronic workload ratio.

Daily load is declared in arbitrary units (minutes times session
RPE, or GPS metres -- the caller declares one unit and sticks to
it).  Acute load is the last seven days, chronic the weekly average
of the last twenty-eight; the ratio is basis points, banded into
under-training, sweet spot, caution and danger.  A player with no
chronic base is named unbased rather than divided by zero, and
return-to-play progression steps are capped by a declared weekly
increase so a rehab plan cannot jump load silently.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("LoadAssessment", "assess_load", "progression_plan",
           "squad_load_report", "weekly_totals")

ACUTE_DAYS = 7
CHRONIC_DAYS = 28


class LoadAssessment(NamedTuple):
    """One player's load picture at the end of the declared series."""

    acute: int
    chronic_weekly: int
    ratio_bp: int | None
    band: str
    monotony_bp: int
    strain: int


def _check_series(daily_loads: tuple[int, ...]) -> None:
    if len(daily_loads) < CHRONIC_DAYS:
        raise RefusalError(
            "load_series_short",
            f"need {CHRONIC_DAYS} days, got {len(daily_loads)}")
    if any(isinstance(load, bool) or not isinstance(load, int) or load < 0
           for load in daily_loads):
        raise RefusalError("load_negative", "daily loads are non-negative integers")


def weekly_totals(daily_loads: tuple[int, ...]) -> tuple[int, ...]:
    """Complete seven-day totals, oldest first, remainder dropped."""
    if any(load < 0 for load in daily_loads):
        raise RefusalError("load_negative", "daily loads are non-negative")
    weeks = len(daily_loads) // ACUTE_DAYS
    return tuple(sum(daily_loads[week * ACUTE_DAYS:(week + 1) * ACUTE_DAYS])
                 for week in range(weeks))


def _band(ratio_bp: int | None) -> str:
    if ratio_bp is None:
        return "unbased"
    if ratio_bp < 8_000:
        return "under"
    if ratio_bp <= 13_000:
        return "sweet_spot"
    if ratio_bp <= 15_000:
        return "caution"
    return "danger"


def assess_load(daily_loads: tuple[int, ...]) -> LoadAssessment:
    """Acute/chronic ratio, monotony and strain for one player."""
    _check_series(daily_loads)
    recent = daily_loads[-CHRONIC_DAYS:]
    acute = sum(recent[-ACUTE_DAYS:])
    chronic_weekly = sum(recent) // 4
    ratio = acute * 10_000 // chronic_weekly if chronic_weekly else None
    mean = acute / ACUTE_DAYS
    variance = sum((load - mean) ** 2 for load in recent[-ACUTE_DAYS:]) / ACUTE_DAYS
    deviation = variance ** 0.5
    monotony = int(mean * 10_000 / deviation) if deviation else 0
    strain = acute * monotony // 10_000
    return LoadAssessment(acute, chronic_weekly, ratio, _band(ratio),
                          monotony, strain)


def progression_plan(current_weekly: int, target_weekly: int, *,
                     max_increase_bp: int = 1_000,
                     max_weeks: int = 12) -> tuple[int, ...]:
    """Weekly load steps from current to target, increase capped.

    Each week grows by at most the declared basis points; the final
    week lands exactly on target.  A target unreachable inside the
    week cap refuses with the reachable ceiling named, so staff
    re-plan instead of quietly overloading the player.
    """
    if current_weekly <= 0 or target_weekly <= 0:
        raise RefusalError("load_progression", "weekly loads are positive")
    if not 0 < max_increase_bp <= 5_000:
        raise RefusalError("load_increase_range", "increase outside 1..5000 bp")
    if not 1 <= max_weeks <= 52:
        raise RefusalError("load_weeks_range", "max weeks outside 1..52")
    if target_weekly <= current_weekly:
        return (target_weekly,)
    steps: list[int] = []
    load = current_weekly
    while load < target_weekly and len(steps) < max_weeks:
        grown = load + max(1, load * max_increase_bp // 10_000)
        load = min(target_weekly, grown)
        steps.append(load)
    if load < target_weekly:
        raise RefusalError(
            "load_progression_unreachable",
            f"reaches {load} of {target_weekly} in {max_weeks} weeks")
    return tuple(steps)


def squad_load_report(series_by_player: dict[int, tuple[int, ...]],
                      ) -> tuple[tuple[int, LoadAssessment], ...]:
    """Assess a squad, danger first, player id breaking ties."""
    if not series_by_player:
        raise RefusalError("load_no_players", "no players declared")
    assessed = [(player_id, assess_load(series))
                for player_id, series in sorted(series_by_player.items())]
    order = {"danger": 0, "caution": 1, "unbased": 2, "under": 3,
             "sweet_spot": 4}
    assessed.sort(key=lambda row: (order[row[1].band],
                                   -(row[1].ratio_bp or 0), row[0]))
    return tuple(assessed)
