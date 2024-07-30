"""Compliance calendar: renewals, clearances, coverage, officials, licensing.
Caller-supplied dates only, exact day arithmetic.  Expiry and coverage end
dates are inclusive (valid on that day, lapsed the day after) unless a
function says otherwise; bad input is refused, never clamped.
"""
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import require_input as _gate
from seasonline.money import basis_points_of

_REQUIRED_KINDS = {1: ("cardiac", "concussion_baseline", "musculoskeletal"),
                   2: ("cardiac", "musculoskeletal"), 3: ("cardiac",), 4: ("general",)}
_KNOWN_KINDS = frozenset({"cardiac", "concussion_baseline", "general", "musculoskeletal", "vision"})
_RENEWAL_TIERS = ((7, "critical", "manager"), (30, "due_soon", "owner"), (90, "watch", "owner"))

class RenewalPlan(NamedTuple):
    owner: str
    status: str  # renewal plan status
    days_until_expiry: int
    reminder_dates: tuple[date, ...]
    escalation: str
    next_action_on: date
class ClearanceRecord(NamedTuple):
    kind: str  # clearance record kind
    cleared_on: date
    expires_on: date
    restrictions: frozenset[str] = frozenset()
class ClearanceVerdict(NamedTuple):
    eligible: bool
    required_kinds: tuple[str, ...]
    missing_kinds: tuple[str, ...]
    lapsed_kinds: tuple[str, ...]
    incompatible_kinds: tuple[str, ...]
    valid_until: date | None
class CoverageReport(NamedTuple):
    covered_days: int
    uncovered_days: int
    gaps: tuple[tuple[date, date], ...]
    coverage_basis_points: int
    longest_gap_days: int
class OfficialGate(NamedTuple):
    may_officiate: bool
    reasons: tuple[str, ...]
    qualification_days_left: int
    assessment_age_days: int
    assessment_valid_until: date
class LicensingCriterion(NamedTuple):
    name: str  # licensing criterion name
    weight: int
    score_bp: int
    mandatory: bool = False
    mandatory_pass_bp: int = 5000
class LicensingResult(NamedTuple):
    weighted_score_bp: int
    passed: bool
    band: str
    mandatory_failures: tuple[str, ...]
    total_weight: int

def document_renewal_plan(owner: str, expires_on: date, today: date) -> RenewalPlan:
    """Renewal status, owner reminder dates and escalation for a document.
    The expiry day itself is still valid (0 days left = critical, not
    overdue).  Lead tiers by days left: >90 current, 31-90 watch, 8-30
    due_soon, 0-7 critical.  Reminders fall 90/30/7/0 days before expiry,
    keeping only those on/after today.  Overdue escalates manager (1-7
    days), compliance_lead (8-30), board (31+), acting today.
    """
    _gate(bool(owner.strip()), "blank_document_owner", "document owner must be named")
    days_left = (expires_on - today).days
    if days_left < 0:
        overdue = -days_left
        escalation = "manager" if overdue <= 7 else "compliance_lead" if overdue <= 30 else "board"
        return RenewalPlan(owner.strip(), "overdue", days_left, (today,), escalation, today)
    status, escalation = next(((s, e) for limit, s, e in _RENEWAL_TIERS if days_left <= limit),
                              ("current", "none"))
    reminders = tuple(expires_on - timedelta(days=offset) for offset in (90, 30, 7, 0)
                      if expires_on - timedelta(days=offset) >= today)
    return RenewalPlan(owner.strip(), status, days_left, reminders, escalation, reminders[0])

def clearance_verdict(tier: int, clearances: tuple[ClearanceRecord, ...], match_on: date,
                      banned_restrictions: frozenset[str] = frozenset()) -> ClearanceVerdict:
    """Medical clearance validity for a competition tier on match day.
    Tier 1 needs cardiac+concussion_baseline+musculoskeletal, tier 2
    cardiac+musculoskeletal, tier 3 cardiac, tier 4 general.  A record
    counts when ``cleared_on <= match_on <= expires_on`` (both inclusive)
    and none of its restrictions is banned for this fixture; any one
    usable record per kind suffices.  Kinds are reported missing (no
    record), lapsed (records but none date-valid) or incompatible
    (date-valid but restriction-banned), in required-kind order.
    ``valid_until`` is the earliest kind expiry when eligible, else None.
    """
    _gate(tier in _REQUIRED_KINDS, "invalid_competition_tier", f"tier {tier} outside 1..4")
    _gate(all(r.strip() for r in banned_restrictions), "blank_restriction", "blank restriction")
    for record in clearances:
        _gate(record.kind in _KNOWN_KINDS, "unknown_clearance_kind", f"kind {record.kind!r}")
        _gate(record.cleared_on <= record.expires_on, "clearance_dates_inverted",
              f"{record.kind} cleared after it expires")
        _gate(all(r.strip() for r in record.restrictions), "blank_record_restriction",
              f"{record.kind} carries a blank restriction")
    required = _REQUIRED_KINDS[tier]
    missing: list[str] = []
    lapsed: list[str] = []
    incompatible: list[str] = []
    kind_expiries: list[date] = []
    for kind in required:
        records = [record for record in clearances if record.kind == kind]
        date_valid = [r for r in records if r.cleared_on <= match_on <= r.expires_on]
        usable = [r for r in date_valid if not r.restrictions & banned_restrictions]
        if usable:
            kind_expiries.append(max(r.expires_on for r in usable))
        elif date_valid:
            incompatible.append(kind)
        elif records:
            lapsed.append(kind)
        if not records:
            missing.append(kind)
    eligible = not (missing or lapsed or incompatible)
    return ClearanceVerdict(eligible, required, tuple(missing), tuple(lapsed),
                            tuple(incompatible), min(kind_expiries) if eligible else None)

def coverage_gaps(season_start: date, season_end: date,
                  coverages: tuple[tuple[date, date], ...]) -> CoverageReport:
    """Insurance coverage union and uncovered gaps over a season timeline.
    Season and coverage intervals are inclusive at both ends; coverage is
    clipped to the season, overlapping or day-adjacent intervals merge
    (one ending the day before another starts leaves no gap), and gaps
    return as inclusive date pairs in order.  Basis points floor.
    """
    _gate(season_start <= season_end, "season_inverted", "season ends before it starts")
    for cover_start, cover_end in coverages:
        _gate(cover_start <= cover_end, "coverage_interval_inverted",
              f"coverage {cover_start}..{cover_end} is inverted")
    clipped = sorted((max(s, season_start), min(e, season_end)) for s, e in coverages
                     if s <= season_end and e >= season_start)
    merged: list[tuple[date, date]] = []
    for cover_start, cover_end in clipped:
        if merged and cover_start <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], cover_end))
        if not merged or cover_start > merged[-1][1] + timedelta(days=1):
            merged.append((cover_start, cover_end))
    gaps: list[tuple[date, date]] = []
    cursor = season_start
    for cover_start, cover_end in merged:
        if cursor < cover_start:
            gaps.append((cursor, cover_start - timedelta(days=1)))
        cursor = max(cursor, cover_end + timedelta(days=1))
    if cursor <= season_end:
        gaps.append((cursor, season_end))
    gap_covered_days = sum((end - start).days + 1 for start, end in merged)
    season_days = (season_end - season_start).days + 1
    longest = max(((end - start).days + 1 for start, end in gaps), default=0)
    return CoverageReport(gap_covered_days, season_days - gap_covered_days, tuple(gaps),
                          basis_points_of(gap_covered_days, season_days), longest)

def official_gate(level: int, required_level: int, qualification_expires_on: date,
                  last_assessment_on: date, match_on: date,
                  assessment_max_age_days: int = 365) -> OfficialGate:
    """Qualification level, expiry and assessment-recency gate for an official.
    Qualification is valid on its expiry day (inclusive).  Assessment age
    is ``match_on - last_assessment_on`` in days and must lie within
    ``0..assessment_max_age_days`` inclusive, so the last valid match day
    is ``assessment_valid_until``.  Reasons list every failure in level,
    expiry, assessment order; day counts stay exact when negative.
    """
    _gate(1 <= level <= 10, "invalid_official_level", f"level {level} outside 1..10")
    _gate(1 <= required_level <= 10, "invalid_required_level", "required level outside 1..10")
    _gate(assessment_max_age_days > 0, "invalid_assessment_age_limit", "age limit must be > 0")
    age_days = (match_on - last_assessment_on).days
    gate_reasons: list[str] = []
    if level < required_level:
        gate_reasons.append("level_below_required")
    if match_on > qualification_expires_on:
        gate_reasons.append("qualification_expired")
    if age_days < 0:
        gate_reasons.append("assessment_in_future")
    elif age_days > assessment_max_age_days:
        gate_reasons.append("assessment_stale")
    return OfficialGate(not gate_reasons, tuple(gate_reasons),
                        (qualification_expires_on - match_on).days, age_days,
                        last_assessment_on + timedelta(days=assessment_max_age_days))

def licensing_score(criteria: tuple[LicensingCriterion, ...],
                    pass_threshold_bp: int = 7000) -> LicensingResult:
    """Weighted club-licensing score; mandatory failures override the total.
    Score is ``sum(weight * score_bp) // sum(weight)`` (floored).  A
    mandatory criterion below its own pass mark fails the club however
    high the weighted score; passing also needs the threshold met
    (inclusive).  Bands for a pass: distinction >=9000bp, merit >=8000bp,
    otherwise pass; any failure bands as fail.  The pass mark of a
    non-mandatory criterion is ignored.
    """
    _gate(1 <= pass_threshold_bp <= 10000, "invalid_pass_threshold", "threshold outside 1..10000")
    _gate(bool(criteria), "no_licensing_criteria", "at least one criterion is required")
    names = [criterion.name.strip() for criterion in criteria]
    _gate(all(names), "blank_criterion_name", "criterion names must be non-blank")
    _gate(len(set(names)) == len(names), "duplicate_criterion", "criterion names must be unique")
    for criterion in criteria:
        _gate(criterion.weight > 0, "invalid_criterion_weight", f"{criterion.name} weight <= 0")
        _gate(0 <= criterion.score_bp <= 10000, "invalid_criterion_score",
              f"{criterion.name} score outside 0..10000bp")
        _gate(not criterion.mandatory or 1 <= criterion.mandatory_pass_bp <= 10000,
              "invalid_mandatory_pass_mark", f"{criterion.name} pass mark outside 1..10000bp")
    total_weight = sum(criterion.weight for criterion in criteria)
    weighted = sum(c.weight * c.score_bp for c in criteria) // total_weight
    failures = tuple(c.name for c in criteria if c.mandatory and c.score_bp < c.mandatory_pass_bp)
    passed = weighted >= pass_threshold_bp and not failures
    band = ("fail" if not passed else "distinction" if weighted >= 9000
            else "merit" if weighted >= 8000 else "pass")
    return LicensingResult(weighted, passed, band, failures, total_weight)
