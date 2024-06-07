"""Pure eligibility core: age bands, roster composition, clearances, bans.

Deterministic arithmetic beside ``domain_eligibility`` (which owns persisted
registrations): reference dates are explicit parameters, intervals are
inclusive at both ends unless stated, and malformed input raises a typed
error with a stable code rather than being clamped or quietly corrected.
"""


from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from seasonline.errors import require_input
from seasonline.timeutil import age_on as _completed_years


@dataclass(frozen=True, slots=True)
class AgeBand:
    min_age: int
    max_age: int


@dataclass(slots=True, frozen=True)
class AgeVerdict:
    age_at_start: int
    category: str
    eligible: bool
    shortfall_years: int
    excess_years: int


@dataclass(frozen=True, slots=True, eq=True)
class RosterPlayer:
    player_id: str
    position: str
    shirt_number: int
    age_group: str


@dataclass(frozen=True, eq=True, slots=True)
class RosterRules:
    min_size: int
    max_size: int
    min_goalkeepers: int
    shirt_min: int
    shirt_max: int
    quotas: tuple[tuple[str, int, int], ...] = ()


@dataclass(slots=True, frozen=True, eq=True)
class RosterAudit:
    size: int
    goalkeepers: int
    ok: bool
    issues: tuple[str, ...]
    group_counts: tuple[tuple[str, int], ...]


@dataclass(slots=True, eq=True, frozen=True)
class Clearance:
    valid_from: date
    valid_until: date


@dataclass(eq=True, frozen=True, slots=True)
class CoverageReport:
    covered_days: int
    season_days: int
    gaps: tuple[tuple[date, date, int], ...]
    next_expiry: date | None
    expiry_bucket: str
    fully_covered: bool


@dataclass(eq=True, slots=True, frozen=True)
class BanInterval:
    start: date
    end: date


@dataclass(frozen=True, slots=True, order=False)
class SuspensionStatus:
    eligible_on_date: bool
    active_until: date | None
    remaining_days: int
    next_ban_start: date | None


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


def _merged(spans: list[tuple[date, date]]) -> list[list[date]]:
    """Merge sorted inclusive spans that overlap or touch on adjacent days."""
    merged: list[list[date]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        if not merged or start > merged[-1][1] + timedelta(days=1):
            merged.append([start, end])
    return merged


def clearance_coverage(clearances: tuple[Clearance, ...], season_start: date,
                       season_end: date, as_of: date) -> CoverageReport:
    """Merge clearances (adjacent days are continuous) over a season window.

    Coverage is clipped to the inclusive season; gaps are the exact uncovered
    stretches.  ``next_expiry`` is the earliest ``valid_until`` on/after
    ``as_of``, bucketed within 7/30/90 days or beyond; with none upcoming the
    bucket is ``expired`` (some clearance exists) or ``no_clearance``.
    """
    require_input(season_start <= season_end, "invalid_season_window",
           f"{season_start}..{season_end}")
    for item in clearances:
        require_input(item.valid_from <= item.valid_until, "invalid_clearance_interval", f"{item}")
    merged = _merged(sorted(
        (max(c.valid_from, season_start), min(c.valid_until, season_end))
        for c in clearances
        if c.valid_until >= season_start and c.valid_from <= season_end))
    clearance_covered_days = sum((end - start).days + 1 for start, end in merged)
    gaps: list[tuple[date, date, int]] = []
    cursor = season_start
    for start, end in merged:
        if cursor < start:
            gaps.append((cursor, start - timedelta(days=1), (start - cursor).days))
        cursor = max(cursor, end + timedelta(days=1))
    if cursor <= season_end:
        gaps.append((cursor, season_end, (season_end - cursor).days + 1))
    upcoming = [c.valid_until for c in clearances if c.valid_until >= as_of]
    next_expiry = min(upcoming) if upcoming else None
    horizon = (next_expiry - as_of).days if next_expiry is not None else -1
    bucket = (("expired" if clearances else "no_clearance") if next_expiry is None else
              "within_7_days" if horizon <= 7 else "within_30_days" if horizon <= 30
              else "within_90_days" if horizon <= 90 else "beyond_90_days")
    season_days = (season_end - season_start).days + 1
    return CoverageReport(clearance_covered_days, season_days, tuple(gaps), next_expiry, bucket,
                          clearance_covered_days == season_days)


def suspension_status(bans: tuple[BanInterval, ...], on: date) -> SuspensionStatus:
    """Eligibility on ``on``; overlapping/adjacent bans merge into one spell.

    ``remaining_days`` counts ``on`` itself, so the last banned day reports 1
    and the first free day reports 0 with ``active_until`` None.
    """
    for ban in bans:
        require_input(ban.start <= ban.end, "invalid_ban_interval", f"{ban}")
    merged = _merged(sorted((ban.start, ban.end) for ban in bans))
    active = next(((s, e) for s, e in merged if s <= on <= e), None)
    following = next((s for s, _ in merged if s > on), None)
    if active is None:
        return SuspensionStatus(True, None, 0, following)
    return SuspensionStatus(False, active[1], (active[1] - on).days + 1, following)
