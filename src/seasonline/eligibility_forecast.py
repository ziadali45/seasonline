"""Eligibility census follow-through: expiry, transitions, quotas.

The census counts who is registered now; this module forecasts who
stops being eligible and when.  Registration expiry is bucketed by
how soon it bites, age bands are projected into next season so a
division can see who ages out before it happens, and homegrown
quota compliance is judged per team with the league shortfall
named.  Pure functions over plain facts; adapters read stored
registrations and players into them.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.eligibility_census import AGE_BANDS
from seasonline.errors import refuse_input_if as _forecast_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date

EXPIRY_BUCKETS = ("already_expired", "within_30_days", "within_90_days",
                  "within_180_days", "later", "no_expiry_recorded")


class ExpiryFact(NamedTuple):
    """One approved registration's eligibility end, if recorded."""

    expiry_player: str
    expiry_team: str
    expiry_until: str | None


class ExpiryForecast(NamedTuple):
    """Registration expiry buckets at a reading date."""

    forecast_buckets: tuple[tuple[str, int], ...]
    forecast_total: int
    forecast_expiring_90: int
    forecast_share_90_bp: int
    forecast_earliest: str | None
    forecast_teams_at_risk: tuple[tuple[str, int], ...]
    forecast_blockers: tuple[str, ...]


def _expiry_bucket(days_left: int | None) -> str:
    """Bucket name for days until expiry; None means unrecorded."""
    if days_left is None:
        return "no_expiry_recorded"
    if days_left < 0:
        return "already_expired"
    if days_left <= 30:
        return "within_30_days"
    if days_left <= 90:
        return "within_90_days"
    if days_left <= 180:
        return "within_180_days"
    return "later"


def registration_expiry_forecast(facts: Sequence[ExpiryFact], *,
                                 as_of: str) -> ExpiryForecast:
    """Forecast when approved registrations stop being eligible.

    Buckets are cumulative in effect but counted exclusively: a
    registration expiring in ten days sits in ``within_30_days``
    only, while ``forecast_expiring_90`` totals every expiry inside
    ninety days including already-expired ones still marked
    approved -- those block, because an approved-but-expired
    registration is a census lie.  Teams at risk are those with an
    expiry inside ninety days, worst first.
    """
    forecast_day = parse_date(as_of, field="as_of")
    forecast_counts = dict.fromkeys(EXPIRY_BUCKETS, 0)
    forecast_risk: dict[str, int] = {}
    forecast_dates: list[date] = []
    for forecast_fact in facts:
        _forecast_bad(not forecast_fact.expiry_player.strip(),
                      "expiry_player", "expiry fact must name a player")
        _forecast_bad(not forecast_fact.expiry_team.strip(),
                      "expiry_team", "expiry fact must name a team")
        if forecast_fact.expiry_until is None:
            forecast_counts["no_expiry_recorded"] += 1
            continue
        forecast_until = parse_date(forecast_fact.expiry_until,
                                    field="eligible_until")
        forecast_dates.append(forecast_until)
        forecast_days = (forecast_until - forecast_day).days
        forecast_counts[_expiry_bucket(forecast_days)] += 1
        if forecast_days <= 90:
            forecast_risk[forecast_fact.expiry_team] = \
                forecast_risk.get(forecast_fact.expiry_team, 0) + 1
    forecast_expiring_90 = sum(forecast_counts[bucket] for bucket in
                               ("already_expired", "within_30_days",
                                "within_90_days"))
    forecast_blockers = tuple(
        blocker for blocker in (
            f"approved_but_expired:{forecast_counts['already_expired']}"
            if forecast_counts["already_expired"] else "",
            f"expiry_not_recorded:{forecast_counts['no_expiry_recorded']}"
            if forecast_counts["no_expiry_recorded"] else "") if blocker)
    return ExpiryForecast(
        forecast_buckets=tuple((bucket, forecast_counts[bucket])
                               for bucket in EXPIRY_BUCKETS),
        forecast_total=len(facts),
        forecast_expiring_90=forecast_expiring_90,
        forecast_share_90_bp=basis_points_of(forecast_expiring_90, len(facts)),
        forecast_earliest=(min(forecast_dates).isoformat()
                           if forecast_dates else None),
        forecast_teams_at_risk=tuple(sorted(
            forecast_risk.items(), key=lambda item: (-item[1], item[0]))),
        forecast_blockers=forecast_blockers)


def age_band_of(age: int) -> str:
    """Census age band for one age; shared with the transition view."""
    _forecast_bad(age < 0, "forecast_age", "age must not be negative")
    if age < 16:
        return AGE_BANDS[0]
    if age <= 17:
        return AGE_BANDS[1]
    if age <= 20:
        return AGE_BANDS[2]
    if age <= 24:
        return AGE_BANDS[3]
    return AGE_BANDS[4]
