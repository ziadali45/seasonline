"""Matchday readiness, expiry forecasting, incident triage and task timing.
All moments are explicit parameters; nothing here reads a wall clock, and
boundaries (horizons, escalation windows, SLA minutes) are exact.
"""

from dataclasses import dataclass as _dc
from datetime import date, datetime

from seasonline.errors import InputError as MatchdayInputError
from seasonline.matchday_incidents import (
    STORED_SEVERITIES,
    CriticalPath,
    IncidentFollowUp,
    IncidentTriage,
    PlanTask,
    critical_path,
    incident_follow_up,
    triage_incident,
)
from seasonline.verdicts import BlockerVerdict

__all__ = ["STORED_SEVERITIES", "CriticalPath", "IncidentFollowUp",
           "IncidentTriage", "PlanTask", "critical_path",
           "incident_follow_up", "triage_incident"]

_READINESS_SPECS = (("venue", 25, "critical"), ("officials", 25, "critical"),
                    ("squads", 20, "major"), ("clearances", 15, "critical"),
                    ("kit", 10, "minor"), ("communications", 5, "minor"))
_SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}
_ESCALATION_MINUTES = {"kit": 60, "communications": 120}
@_dc(frozen=True, slots=True)
class ReadinessFacts:
    venue_confirmed: bool
    officials_confirmed: bool
    squads_registered: bool
    clearances_valid: bool
    kit_issued: bool
    communications_sent: bool


@_dc(slots=True, frozen=True)
class ReadinessReport(BlockerVerdict):
    verdict: str
    score: int
    completed: tuple[str, ...]
    minutes_to_kickoff: int  # at assessment time


@_dc(frozen=True, slots=True, eq=True)
class ExpiryItem:
    subject_id: int
    kind: str  # "document" or "clearance"
    expires_on: date


@_dc(eq=True, frozen=True, slots=True)
class ExpiryBucket:
    label: str
    horizon_days: int | None
    subject_ids: tuple[int, ...]


def readiness_checklist(facts: ReadinessFacts, kickoff: datetime,
                        assessed_at: datetime) -> ReadinessReport:
    """Score supplied readiness facts out of 100 and order the blockers.
    Weights: venue/officials 25, squads 20, clearances 15, kit 10,
    communications 5.  Missing kit within 60 minutes of kickoff, or missing
    communications within 120, escalates minor to major.  Any critical or
    major blocker blocks; minor-only is conditional; none is ready.
    """
    if assessed_at > kickoff:
        raise MatchdayInputError("assessment_after_kickoff", "assessment is after kickoff")
    minutes_left = int((kickoff - assessed_at).total_seconds() // 60)
    confirmed = (facts.venue_confirmed, facts.officials_confirmed, facts.squads_registered,
                 facts.clearances_valid, facts.kit_issued, facts.communications_sent)
    blockers: list[tuple[str, str, int]] = []
    completed: list[str] = []
    score = 0
    for (name, weight, severity), done in zip(_READINESS_SPECS, confirmed, strict=True):
        if done:
            completed.append(name)
            score += weight
        if not done:
            escalated = (severity == "minor"
                         and minutes_left <= _ESCALATION_MINUTES[name])
            blockers.append((name, "major" if escalated else severity, weight))
    ordered_blockers = tuple(sorted(blockers,
                                    key=lambda b: (_SEVERITY_RANK[b[1]], -b[2])))  # ties keep order
    verdict = "ready" if not ordered_blockers else (
        "conditional" if all(b[1] == "minor" for b in ordered_blockers) else "blocked")
    return ReadinessReport(verdict, score, tuple(completed), minutes_left,
                           blockers=ordered_blockers)


def expiry_forecast(items: tuple[ExpiryItem, ...], as_of: date,
                    horizons: tuple[int, ...] = (7, 30, 90)) -> tuple[ExpiryBucket, ...]:
    """Bucket documents/clearances by days until expiry, bands disjoint.
    Expiring on ``as_of`` is still valid and lands in the first horizon
    band (upper bounds inclusive); yesterday is expired.  Ids inside a
    bucket order by expiry date, then kind, then subject id.
    """
    if any(h <= 0 for h in horizons) or list(horizons) != sorted(set(horizons)):
        raise MatchdayInputError("invalid_horizons", "horizons must increase from positive")
    seen_keys: set[tuple[str, int]] = set()
    for item in items:
        if item.kind not in ("document", "clearance"):
            raise MatchdayInputError("unknown_expiry_kind", f"unknown kind {item.kind!r}")
        if item.subject_id <= 0:
            raise MatchdayInputError("invalid_expiry_item", "subject_id must be positive")
        if (item.kind, item.subject_id) in seen_keys:
            raise MatchdayInputError("duplicate_expiry_item",
                                     f"{item.kind} {item.subject_id} listed twice")
        seen_keys.add((item.kind, item.subject_id))
    ordered_items = sorted(items, key=lambda i: (i.expires_on, i.kind, i.subject_id))
    dated = [((item.expires_on - as_of).days, item) for item in ordered_items]
    ranges: list[tuple[str, int | None, int | None, int | None]] = [("expired", None, None, -1)]
    previous = -1
    for horizon in horizons:
        ranges.append((f"due_within_{horizon}_days", horizon, previous, horizon))
        previous = horizon
    ranges.append(("later", None, previous, None))
    buckets = []
    for label, horizon_days, low, high in ranges:
        ids = tuple(item.subject_id for delta, item in dated
                    if (low is None or delta > low) and (high is None or delta <= high))
        buckets.append(ExpiryBucket(label, horizon_days, ids))
    return tuple(buckets)


