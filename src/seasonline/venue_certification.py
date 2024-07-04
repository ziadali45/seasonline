"""Venue certification, inspection and hosting eligibility.

Pure functions over caller-supplied venue facts and inspection
scores.  Certification is a ladder (A highest): a venue holds the
highest level whose every requirement it meets, and the blockers
for the next level up are named so remedial work has a target.
Inspection scores expire, remedial items carry deadlines, and a
division tier may only be hosted at or above its certified floor.
Nothing is derated or upgraded silently.
"""

from collections.abc import Sequence
from datetime import timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _venue_bad
from seasonline.timeutil import add_months, parse_date

SURFACES = ("grass", "hybrid", "artificial", "hard")


class VenueFacts(NamedTuple):
    """Physical facts a certification judgement reads."""

    facts_capacity: int
    facts_floodlight_lux: int
    facts_surface: str
    facts_pitches: int
    facts_changing_rooms: int = 2


class Certification(NamedTuple):
    """Certified level plus what the next level up still needs."""

    certified_level: str
    certified_next_level: str | None
    certified_next_blockers: tuple[str, ...]
    certified_capacity: int


# level, min capacity, min floodlight lux, surfaces, min pitches, rooms
_LEVELS = (
    ("A", 5000, 500, ("grass", "hybrid"), 2, 4),
    ("B", 2000, 200, ("grass", "hybrid", "artificial"), 1, 4),
    ("C", 500, 100, ("grass", "hybrid", "artificial"), 1, 2),
    ("D", 100, 0, SURFACES, 1, 2),
    ("E", 0, 0, SURFACES, 1, 0),
)


def _level_blockers(facts: VenueFacts,
                    level_row: tuple[str, int, int, tuple[str, ...], int, int],
                    ) -> tuple[str, ...]:
    """Every requirement of one level the venue fails, with numbers."""
    level, min_capacity, min_lux, surfaces, min_pitches, min_rooms = level_row
    return tuple(blocker for blocker in (
        f"capacity:{facts.facts_capacity}/{min_capacity}"
        if facts.facts_capacity < min_capacity else "",
        f"floodlights:{facts.facts_floodlight_lux}/{min_lux}lux"
        if facts.facts_floodlight_lux < min_lux else "",
        f"surface:{facts.facts_surface}_not_for_{level}"
        if facts.facts_surface not in surfaces else "",
        f"pitches:{facts.facts_pitches}/{min_pitches}"
        if facts.facts_pitches < min_pitches else "",
        f"changing_rooms:{facts.facts_changing_rooms}/{min_rooms}"
        if facts.facts_changing_rooms < min_rooms else "") if blocker)


def certify_venue(facts: VenueFacts) -> Certification:
    """Highest certification level the venue's facts support.

    Level E is the floor every venue with a pitch holds, so the
    judgement always answers; the blockers named are for the level
    immediately above the one certified, the remedial target.
    """
    _venue_bad(facts.facts_capacity < 0, "venue_capacity_negative",
               "venue capacity must not be negative")
    _venue_bad(not 0 <= facts.facts_floodlight_lux <= 5000,
               "venue_floodlight_lux", "floodlight lux must lie in 0..5000")
    _venue_bad(facts.facts_surface not in SURFACES, "venue_surface",
               f"venue surface must be one of {SURFACES}")
    _venue_bad(not 1 <= facts.facts_pitches <= 50, "venue_pitches_range",
               "venue pitches must lie in 1..50")
    _venue_bad(not 0 <= facts.facts_changing_rooms <= 40,
               "venue_changing_rooms", "changing rooms must lie in 0..40")
    held_index = next(index for index, level_row in enumerate(_LEVELS)
                      if not _level_blockers(facts, level_row))
    next_row = _LEVELS[held_index - 1] if held_index else None
    return Certification(
        certified_level=_LEVELS[held_index][0],
        certified_next_level=next_row[0] if next_row else None,
        certified_next_blockers=(_level_blockers(facts, next_row)
                                 if next_row else ()),
        certified_capacity=facts.facts_capacity)


class InspectionItem(NamedTuple):
    """One checklist item: scored 0..100, critical items gate alone."""

    item_name: str
    item_score: int
    item_critical: bool = False
    item_weight_bp: int = 1000


class InspectionVerdict(NamedTuple):
    """Checklist outcome with expiry and remedial deadlines."""

    inspection_score_bp: int
    inspection_passed: bool
    inspection_failed_items: tuple[str, ...]
    inspection_critical_failures: tuple[str, ...]
    inspection_valid_until: str
    inspection_days_left: int
    inspection_remedial_due_on: str | None


def inspection_verdict(items: Sequence[InspectionItem], *,
                       inspected_on: str, as_of: str,
                       pass_score: int = 70,
                       valid_months: int = 12,
                       remedial_days: int = 30) -> InspectionVerdict:
    """Score an inspection checklist and date its consequences.

    The weighted score is basis points of the maximum; weights need
    not sum to 10000 because the score normalises by their total.
    Passing needs the weighted mean at ``pass_score`` and no
    critical item below it -- a failed floodlight test cannot be
    averaged away by tidy changing rooms.  Validity runs
    ``valid_months`` from inspection; failed items set a remedial
    deadline ``remedial_days`` after inspection.
    """
    _venue_bad(not items, "venue_inspection_empty",
               "an inspection needs at least one checklist item")
    _venue_bad(not 1 <= pass_score <= 100, "venue_inspection_pass_score",
               "pass score must lie in 1..100")
    _venue_bad(not 1 <= valid_months <= 60, "venue_inspection_validity",
               "inspection validity must lie in 1..60 months")
    _venue_bad(not 1 <= remedial_days <= 365, "venue_remedial_days",
               "remedial window must lie in 1..365 days")
    item_names = [item.item_name for item in items]
    _venue_bad(any(not name.strip() for name in item_names),
               "venue_inspection_item_blank", "checklist items must be named")
    _venue_bad(len(set(item_names)) != len(item_names),
               "venue_inspection_item_duplicate",
               "each checklist item is scored once")
    _venue_bad(any(not 0 <= item.item_score <= 100 for item in items),
               "venue_inspection_score_range", "item scores lie in 0..100")
    _venue_bad(any(not 1 <= item.item_weight_bp <= 10_000 for item in items),
               "venue_inspection_weight", "item weights lie in 1..10000bp")
    inspected_day = parse_date(inspected_on, field="inspected_on")
    inspection_reading_day = parse_date(as_of, field="as_of")
    _venue_bad(inspected_day > inspection_reading_day, "venue_inspection_future",
               "an inspection cannot be judged before it happens")
    weight_total = sum(item.item_weight_bp for item in items)
    score_bp = (sum(item.item_score * item.item_weight_bp for item in items)
                * 100 // weight_total)
    failed_items = tuple(item.item_name for item in items
                         if item.item_score < pass_score)
    critical_failures = tuple(item.item_name for item in items
                              if item.item_critical
                              and item.item_score < pass_score)
    valid_until = add_months(inspected_day, valid_months)
    return InspectionVerdict(
        inspection_score_bp=score_bp,
        inspection_passed=score_bp >= pass_score * 100
        and not critical_failures,
        inspection_failed_items=failed_items,
        inspection_critical_failures=critical_failures,
        inspection_valid_until=valid_until.isoformat(),
        inspection_days_left=(valid_until - inspection_reading_day).days,
        inspection_remedial_due_on=(
            (inspected_day + timedelta(days=remedial_days)).isoformat()
            if failed_items else None))


# Highest division tier each certification level may host (tier 1 top).
_HOSTING_FLOOR = {"A": 1, "B": 2, "C": 4, "D": 6, "E": 8}


class HostingVerdict(NamedTuple):
    """Whether a certified venue may host a tier, at what capacity."""

    hosting_eligible: bool
    hosting_blockers: tuple[str, ...]
    hosting_safe_capacity: int
    hosting_derated_places: int
    hosting_highest_tier: int


def hosting_verdict(certification: Certification, *, division_tier: int,
                    safety_bp: int = 9000,
                    inspection: InspectionVerdict | None = None,
                    expected_attendance: int | None = None) -> HostingVerdict:
    """Judge hosting a division tier at a certified venue.

    Level A hosts tier 1, B tier 2, C tiers 3-4, D tiers 5-6 and E
    tier 7 and below.  Safe capacity derates the certified capacity
    by ``safety_bp`` (floored, remainder named as derated places);
    an expired or failed inspection blocks hosting outright, and an
    expected crowd beyond safe capacity blocks with the overage.
    """
    _venue_bad(not 1 <= division_tier <= 20, "venue_hosting_tier",
               "division tier must lie in 1..20")
    _venue_bad(not 1 <= safety_bp <= 10_000, "venue_safety_bp",
               "safety derating must lie in 1..10000bp")
    _venue_bad(expected_attendance is not None and expected_attendance < 0,
               "venue_expected_attendance",
               "expected attendance must not be negative")
    highest_tier = _HOSTING_FLOOR[certification.certified_level]
    safe_capacity = certification.certified_capacity * safety_bp // 10_000
    hosting_blockers = tuple(blocker for blocker in (
        f"certification:{certification.certified_level}_hosts_tier_"
        f"{highest_tier}_and_below"
        if division_tier < highest_tier else "",
        "inspection_failed" if inspection is not None
        and not inspection.inspection_passed else "",
        f"inspection_expired:{-inspection.inspection_days_left}d"
        if inspection is not None and inspection.inspection_days_left < 0
        else "",
        f"attendance_over_safe_capacity:{expected_attendance}/{safe_capacity}"
        if expected_attendance is not None
        and expected_attendance > safe_capacity else "") if blocker)
    return HostingVerdict(
        hosting_eligible=not hosting_blockers,
        hosting_blockers=hosting_blockers,
        hosting_safe_capacity=safe_capacity,
        hosting_derated_places=certification.certified_capacity - safe_capacity,
        hosting_highest_tier=highest_tier)
