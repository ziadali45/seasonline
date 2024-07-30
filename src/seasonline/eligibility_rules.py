"""Pure eligibility core: age bands, roster composition, clearances, bans.

Deterministic arithmetic beside ``domain_eligibility`` (which owns persisted
registrations): reference dates are explicit parameters, intervals are
inclusive at both ends unless stated, and malformed input raises a typed
error with a stable code rather than being clamped or quietly corrected.
"""


from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass as _eligibility_dc
from datetime import date

from seasonline.eligibility_coverage import (
    BanInterval,
    Clearance,
    CoverageReport,
    SuspensionStatus,
    clearance_coverage,
    suspension_status,
)
from seasonline.errors import require_input

__all__ = ["BanInterval", "Clearance", "CoverageReport",
           "SuspensionStatus", "clearance_coverage", "suspension_status"]
from seasonline.timeutil import age_on as _completed_years


@_eligibility_dc(frozen=True, slots=True)
class AgeBand:
    min_age: int
    max_age: int


@_eligibility_dc(slots=True, frozen=True)
class AgeVerdict:
    age_at_start: int
    category: str
    eligible: bool
    shortfall_years: int
    excess_years: int


@_eligibility_dc(frozen=True, slots=True, eq=True)
class RosterPlayer:
    player_id: str
    position: str
    shirt_number: int
    age_group: str


@_eligibility_dc(frozen=True, eq=True, slots=True)
class RosterRules:
    min_size: int
    max_size: int
    min_goalkeepers: int
    shirt_min: int
    shirt_max: int
    quotas: tuple[tuple[str, int, int], ...] = ()


@_eligibility_dc(slots=True, frozen=True, eq=True)
class RosterAudit:
    size: int
    goalkeepers: int
    ok: bool
    issues: tuple[str, ...]
    group_counts: tuple[tuple[str, int], ...]


def age_on(born: date, on: date) -> int:
    """Whole years old on ``on``; a 29 Feb birthday falls on 1 Mar off-leap."""
    require_input(born <= on, "born_after_reference", f"born {born} after {on}")
    return _completed_years(born, on)


def age_band_codes(age: int, division: Mapping[str, object]) -> tuple[str, ...]:
    """Blocker band_codes for ``age`` against an optional inclusive band.

    Registration findings and the division audit judge the same band;
    the band_codes (and their order) live here so the two readings cannot
    drift on boundary ages, which are inside the band.
    """
    min_age, max_age = division.get("min_age"), division.get("max_age")
    band_codes: list[str] = []
    if isinstance(min_age, int) and age < min_age:
        band_codes.append("age_below_minimum")
    if isinstance(max_age, int) and age > max_age:
        band_codes.append("age_above_maximum")
    return tuple(band_codes)


def check_age_band(born: date, band: AgeBand, season_start: date,
                   playing_up_years: int = 0) -> AgeVerdict:
    """Judge age at ``season_start`` against an inclusive band.

    Playing up lets a younger player join an older division when the shortfall
    is at most ``playing_up_years`` (0-3); playing down is never allowed, so
    exceeding ``max_age`` fails however small the excess.
    """
    require_input(0 <= band.min_age <= band.max_age <= 99, "invalid_age_band", f"band {band}")
    require_input(0 <= playing_up_years <= 3, "invalid_playing_up", f"years {playing_up_years}")
    age = age_on(born, season_start)
    if age > band.max_age:
        return AgeVerdict(age, "too_old", False, 0, age - band.max_age)
    if age >= band.min_age:
        return AgeVerdict(age, "in_band", True, 0, 0)
    shortfall = band.min_age - age
    category = "playing_up" if shortfall <= playing_up_years else "too_young"
    return AgeVerdict(age, category, category == "playing_up", shortfall, 0)


def audit_roster(players: tuple[RosterPlayer, ...], rules: RosterRules) -> RosterAudit:
    """Audit squad composition, reporting every breach as a stable code.

    Breaches are data, not exceptions: size, goalkeeper minimum, blank fields,
    duplicate ids/shirts, shirt range and age-group quotas appear in
    ``issues`` in that fixed order.  Only malformed *rules* raise.
    """
    require_input(1 <= rules.min_size <= rules.max_size <= 60, "invalid_roster_size", f"{rules}")
    require_input(0 <= rules.min_goalkeepers <= rules.max_size,
           "invalid_goalkeeper_minimum", f"{rules.min_goalkeepers}")
    require_input(1 <= rules.shirt_min <= rules.shirt_max <= 999,
           "invalid_shirt_range", f"{rules.shirt_min}-{rules.shirt_max}")
    quota_groups = [group for group, _, _ in rules.quotas]
    require_input(len(set(quota_groups)) == len(quota_groups),
           "invalid_age_quota", "duplicate quota group")
    for group, low, high in rules.quotas:
        require_input(bool(group.strip()) and 0 <= low <= high,
               "invalid_age_quota", f"{group}:{low}-{high}")
    size = len(players)
    keepers = sum(1 for p in players if p.position.strip().casefold() == "goalkeeper")
    issues = [f"roster_too_small:{size}<{rules.min_size}"] if size < rules.min_size else []
    issues += [f"roster_too_large:{size}>{rules.max_size}"] if size > rules.max_size else []
    issues += ([f"goalkeepers_short:{keepers}<{rules.min_goalkeepers}"]
               if keepers < rules.min_goalkeepers else [])
    for index, player in enumerate(players):
        issues += [f"blank_player_id:{index}"] if not player.player_id.strip() else []
        issues += [f"blank_position:{player.player_id}"] if not player.position.strip() else []
        issues += [f"blank_age_group:{player.player_id}"] if not player.age_group.strip() else []
    issues += [f"duplicate_player:{pid}x{n}" for pid, n in
               sorted(Counter(p.player_id for p in players).items()) if n > 1 and pid.strip()]
    issues += [f"duplicate_shirt:{shirt}x{n}" for shirt, n in
               sorted(Counter(p.shirt_number for p in players).items()) if n > 1]
    issues += [f"shirt_out_of_range:{p.player_id}={p.shirt_number}" for p in players
               if not rules.shirt_min <= p.shirt_number <= rules.shirt_max]
    counts = Counter(p.age_group for p in players if p.age_group.strip())
    for group, quota_min, quota_max in rules.quotas:
        under = counts[group] < quota_min
        issues += [f"quota_under:{group}={counts[group]}<{quota_min}"] if under else []
        over = counts[group] > quota_max
        issues += [f"quota_over:{group}={counts[group]}>{quota_max}"] if over else []
    if rules.quotas:
        issues += [f"unknown_age_group:{g}" for g in sorted(set(counts) - set(quota_groups))]
    return RosterAudit(size, keepers, not issues, tuple(issues),
                       tuple(sorted(counts.items())))
