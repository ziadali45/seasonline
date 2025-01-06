"""Venue and official readiness: certification expiry and coverage.

A venue or official is ready only while its paperwork is.  This
module forecasts certification and licence expiry from document
facts, judges official grade coverage per division tier, and
combines venue facts into one readiness verdict.  Pure functions
over plain facts; adapters read stored documents, officials and
venues into them.  Nothing is derated or extended silently --
expired means expired, named with the days overdue.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _ready_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date

CERT_OWNERS = ("venue", "official", "league", "team", "player")
CERT_BUCKETS = ("expired", "within_30_days", "within_90_days",
                "within_180_days", "later", "no_expiry")


class CertFact(NamedTuple):
    """One certification document: owner, kind and expiry."""

    cert_owner_type: str
    cert_owner: str
    cert_kind: str
    cert_expires_on: str | None
    cert_status: str = "valid"


class CertForecast(NamedTuple):
    """Certification expiry forecast across owners."""

    cert_buckets: tuple[tuple[str, int], ...]
    cert_total: int
    cert_expired: tuple[str, ...]
    cert_expiring_90: int
    cert_share_90_bp: int
    cert_next_expiry: str | None
    cert_blockers: tuple[str, ...]


def _cert_bucket(days_left: int | None) -> str:
    """Bucket name for days until a certificate expires."""
    if days_left is None:
        return "no_expiry"
    if days_left < 0:
        return "expired"
    if days_left <= 30:
        return "within_30_days"
    if days_left <= 90:
        return "within_90_days"
    if days_left <= 180:
        return "within_180_days"
    return "later"


def certification_expiry_forecast(facts: Sequence[CertFact], *,
                                  as_of: str) -> CertForecast:
    """Forecast certification expiry for venues and officials.

    Only ``valid`` and ``expiring`` documents count -- a superseded
    or already-marked-expired document is history, not readiness.
    A valid document whose expiry has passed blocks by name: the
    stored status and the calendar disagree, and the calendar wins.
    ``cert_next_expiry`` is the soonest future expiry, the date the
    next renewal must beat.
    """
    cert_day = parse_date(as_of, field="as_of")
    cert_counts = dict.fromkeys(CERT_BUCKETS, 0)
    cert_expired_names: list[str] = []
    cert_future_dates: list[str] = []
    cert_live_total = 0
    for cert_fact in facts:
        _ready_bad(cert_fact.cert_owner_type not in CERT_OWNERS,
                   "cert_owner_type",
                   f"certification owner must be one of {CERT_OWNERS}")
        _ready_bad(not cert_fact.cert_owner.strip(), "cert_owner",
                   "certification fact must name its owner")
        _ready_bad(not cert_fact.cert_kind.strip(), "cert_kind",
                   "certification fact must name its kind")
        if cert_fact.cert_status not in ("valid", "expiring"):
            continue
        cert_live_total += 1
        if cert_fact.cert_expires_on is None:
            cert_counts["no_expiry"] += 1
            continue
        cert_expires = parse_date(cert_fact.cert_expires_on, field="expires_on")
        cert_days = (cert_expires - cert_day).days
        cert_counts[_cert_bucket(cert_days)] += 1
        if cert_days < 0:
            cert_expired_names.append(
                f"{cert_fact.cert_owner_type}:{cert_fact.cert_owner}:"
                f"{cert_fact.cert_kind}:{-cert_days}d_overdue")
        else:
            cert_future_dates.append(cert_expires.isoformat())
    cert_expiring_90 = sum(cert_counts[bucket] for bucket in
                           ("expired", "within_30_days", "within_90_days"))
    return CertForecast(
        cert_buckets=tuple((bucket, cert_counts[bucket])
                           for bucket in CERT_BUCKETS),
        cert_total=cert_live_total,
        cert_expired=tuple(sorted(cert_expired_names)),
        cert_expiring_90=cert_expiring_90,
        cert_share_90_bp=basis_points_of(cert_expiring_90, cert_live_total),
        cert_next_expiry=min(cert_future_dates) if cert_future_dates else None,
        cert_blockers=tuple(
            blocker for blocker in (
                f"certification_expired:{len(cert_expired_names)}"
                if cert_expired_names else "",
                f"certification_no_expiry:{cert_counts['no_expiry']}"
                if cert_counts["no_expiry"] else "") if blocker))
