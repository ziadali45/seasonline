"""Appointment gates: grade against tier, and declared conflicts.

Pure functions over caller-supplied grades, clubs and declarations.
The grade floor itself lives in ``fixture_constraints`` (one home);
this module adds what appointment planning needs around it: headroom
against the floor, the tiers a grade may cover, and conflict-of-
interest declarations whose cooling-off period has not yet run.
A declared conflict blocks until its cooling-off ends; it is never
waived silently because the match is short of officials.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _appoint_bad
from seasonline.fixture_constraints import required_official_level
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date

CONFLICT_RELATIONS = ("member", "family", "former-player", "employee", "sponsor")


def _checked_grade(grade: int) -> int:
    """Grade in the catalogue's 1..10 range, refused outside it."""
    _appoint_bad(not 1 <= grade <= 10, "appointment_grade_range",
                 "official grade must lie in 1..10")
    return grade


class ConflictDeclaration(NamedTuple):
    """One declared club interest; ``ended_on`` is None while it lasts."""

    declaration_club: str
    declaration_relation: str
    declaration_ended_on: str | None = None


class AppointmentGate(NamedTuple):
    """Eligibility of one graded official for one tier and role."""

    gate_required_level: int
    gate_headroom: int
    gate_eligible: bool
    gate_blockers: tuple[str, ...]
    gate_development: bool


def eligible_tiers(grade: int, assignment_role: str, *,
                   max_tier: int = 10) -> tuple[int, ...]:
    """Tiers whose grade floor ``grade`` meets for ``assignment_role``.

    Tier 1 is the top flight and carries the highest floor, so the
    eligible set is a suffix of the tier range; an official graded
    below every floor still covers the lowest tiers, whose floor is
    1, which is where new officials earn observed matches.
    """
    _checked_grade(grade)
    _appoint_bad(not 1 <= max_tier <= 20, "appointment_max_tier",
                 "maximum tier must lie in 1..20")
    return tuple(tier for tier in range(1, max_tier + 1)
                 if grade >= required_official_level(tier, assignment_role))


def _conflict_blockers(declarations: Sequence[ConflictDeclaration], *,
                       match_clubs: tuple[str, str], match_on: str,
                       cooling_off_days: int) -> tuple[str, ...]:
    """Declarations still cooling off against either match club."""
    match_day = parse_date(match_on, field="match_on")
    conflict_blockers: list[str] = []
    for declaration in declarations:
        _appoint_bad(not declaration.declaration_club.strip(),
                     "appointment_conflict_club",
                     "declared conflict club must be non-blank")
        _appoint_bad(declaration.declaration_relation not in CONFLICT_RELATIONS,
                     "appointment_conflict_relation",
                     f"conflict relation must be one of {CONFLICT_RELATIONS}")
        if declaration.declaration_club not in match_clubs:
            pass  # an interest in a third club does not touch this match
        elif declaration.declaration_ended_on is None:
            conflict_blockers.append(f"conflict_current:{declaration.declaration_club}"
                            f":{declaration.declaration_relation}")
        if declaration.declaration_club in match_clubs \
                and declaration.declaration_ended_on is not None:
            ended_day = parse_date(declaration.declaration_ended_on,
                                   field="declaration_ended_on")
            _appoint_bad(ended_day > match_day, "appointment_conflict_future",
                         "a conflict cannot end after the match it affects")
            cooled_days = (match_day - ended_day).days
            if cooled_days < cooling_off_days:
                conflict_blockers.append(
                    f"conflict_cooling_off:{declaration.declaration_club}"
                    f":{cooling_off_days - cooled_days}d_left")
    return tuple(conflict_blockers)


def appointment_gate(grade: int, *, division_tier: int,
                     assignment_role: str, home_club: str, away_club: str,
                     match_on: str,
                     declarations: Sequence[ConflictDeclaration] = (),
                     cooling_off_days: int = 365) -> AppointmentGate:
    """Judge one appointment: grade floor plus declared conflicts.

    ``gate_development`` marks an appointment at least three grades
    above the floor in a lower tier -- legal, but the panel should
    know a senior official is covering a development fixture while
    harder matches may go short.  Cooling-off runs from the day the
    interest ended; the day it completes is clear.
    """
    grade = _checked_grade(grade)
    _appoint_bad(not home_club.strip() or not away_club.strip(),
                 "appointment_club_blank", "match clubs must be named")
    _appoint_bad(home_club == away_club, "appointment_clubs_same",
                 "a match needs two different clubs")
    _appoint_bad(not 0 <= cooling_off_days <= 3650,
                 "appointment_cooling_off",
                 "cooling-off must lie in 0..3650 days")
    required_level = required_official_level(division_tier, assignment_role)
    headroom = grade - required_level
    gate_blockers = (
        (f"grade_below_floor:{grade}<{required_level}",) if headroom < 0 else ()
    ) + _conflict_blockers(declarations, match_clubs=(home_club, away_club),
                           match_on=match_on,
                           cooling_off_days=cooling_off_days)
    return AppointmentGate(
        gate_required_level=required_level, gate_headroom=headroom,
        gate_eligible=not gate_blockers, gate_blockers=gate_blockers,
        gate_development=headroom >= 3 and division_tier >= 4)


class OfferRecord(NamedTuple):
    """One appointment offer and how the official answered it."""

    offer_official_id: int
    offer_match_on: str
    offer_status: str
    offer_responded_on: str | None = None


class DeclinePattern(NamedTuple):
    """Availability behaviour of one official over judged offers."""

    pattern_official_id: int
    pattern_offers: int
    pattern_declines: int
    pattern_decline_bp: int
    pattern_late_declines: int
    pattern_no_shows: int
    pattern_completed: int
    pattern_flags: tuple[str, ...]


OFFER_STATUSES = ("offered", "confirmed", "declined", "completed", "no-show")


def decline_patterns(offers: Sequence[OfferRecord], *,
                     late_decline_days: int = 2,
                     chronic_decline_bp: int = 4000,
                     chronic_min_offers: int = 5) -> tuple[DeclinePattern, ...]:
    """Per-official decline behaviour, worst decline rate first.

    A decline answered within ``late_decline_days`` of the match is
    late: the panel loses its replacement window.  ``chronic_decliner``
    needs both the rate and a minimum offer base, so one decline from
    two offers flags nobody; two no-shows flag ``unreliable`` at any
    base.  Pending offers count in the base but in no outcome.
    """
    _appoint_bad(not offers, "appointment_offers_empty",
                "at least one appointment offer is required")
    _appoint_bad(not 0 <= late_decline_days <= 30,
                 "appointment_late_decline_days",
                 "late-decline window must lie in 0..30 days")
    _appoint_bad(not 1 <= chronic_decline_bp <= 10_000,
                 "appointment_chronic_bp",
                 "chronic decline rate must lie in 1..10000bp")
    _appoint_bad(not 1 <= chronic_min_offers <= 100,
                 "appointment_chronic_offers",
                 "chronic minimum offers must lie in 1..100")
    by_official: dict[int, list[OfferRecord]] = {}
    for offer in offers:
        _appoint_bad(offer.offer_official_id < 1, "appointment_offer_official",
                     "offer official id must be positive")
        _appoint_bad(offer.offer_status not in OFFER_STATUSES,
                     "appointment_offer_status",
                     f"offer status must be one of {OFFER_STATUSES}")
        parse_date(offer.offer_match_on, field="offer_match_on")
        if offer.offer_responded_on is not None:
            responded_day = parse_date(offer.offer_responded_on,
                                       field="offer_responded_on")
            match_day = parse_date(offer.offer_match_on, field="offer_match_on")
            _appoint_bad(responded_day > match_day,
                         "appointment_response_after_match",
                         "an offer cannot be answered after the match")
        by_official.setdefault(offer.offer_official_id, []).append(offer)
    patterns: list[DeclinePattern] = []
    for pattern_id, judged_offers in by_official.items():
        declines = [offer for offer in judged_offers
                    if offer.offer_status == "declined"]
        late_declines = sum(
            1 for offer in declines if offer.offer_responded_on is not None
            and (parse_date(offer.offer_match_on, field="offer_match_on")
                 - parse_date(offer.offer_responded_on,
                              field="offer_responded_on")).days
            <= late_decline_days)
        no_shows = sum(1 for offer in judged_offers
                       if offer.offer_status == "no-show")
        decline_bp = basis_points_of(len(declines), len(judged_offers))
        pattern_flags = tuple(flag for flag in (
            "chronic_decliner" if decline_bp >= chronic_decline_bp
            and len(judged_offers) >= chronic_min_offers else "",
            "late_declines" if late_declines >= 2 else "",
            "unreliable" if no_shows >= 2 else "") if flag)
        patterns.append(DeclinePattern(
            pattern_official_id=pattern_id, pattern_offers=len(judged_offers),
            pattern_declines=len(declines), pattern_decline_bp=decline_bp,
            pattern_late_declines=late_declines, pattern_no_shows=no_shows,
            pattern_completed=sum(1 for offer in judged_offers
                                  if offer.offer_status == "completed"),
            pattern_flags=pattern_flags))
    return tuple(sorted(patterns, key=lambda pattern: (
        -pattern.pattern_decline_bp, -pattern.pattern_no_shows,
        pattern.pattern_official_id)))


def unavailable_on(unavailable: Sequence[tuple[str, str]], *,
                   match_on: str) -> tuple[str, str] | None:
    """Declared unavailability range covering ``match_on``, if any.

    Ranges are inclusive at both ends; overlapping declarations are
    legal (a holiday inside a work trip) and the earliest-starting
    covering range is named so the answer is order-independent.
    """
    judged_match_day = parse_date(match_on, field="match_on")
    covering: list[tuple[str, str]] = []
    for range_start, range_end in unavailable:
        start_day = parse_date(range_start, field="unavailable_from")
        end_day = parse_date(range_end, field="unavailable_until")
        _appoint_bad(start_day > end_day, "appointment_unavailable_span",
                     "unavailability starts after it ends")
        if start_day <= judged_match_day <= end_day:
            covering.append((range_start, range_end))
    return min(covering) if covering else None
