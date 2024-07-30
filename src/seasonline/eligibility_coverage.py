"""Clearance coverage and suspension spells over inclusive dates.

Split from ``eligibility_rules`` at the coverage seam: age bands
and roster composition stay there, while merged clearance spans,
coverage gaps and ban spells live here.  ``eligibility_rules``
re-exports the public names.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from seasonline.errors import require_input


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
