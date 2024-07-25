"""Pure planning arithmetic for appointing match officials: explicit moments,
integer cents, and stable reason codes instead of silent exclusions.
"""

from dataclasses import dataclass as _officials_dc
from datetime import datetime, timedelta

from seasonline.errors import InputError, refuse_input_if
from seasonline.money import basis_points_of

_ROLE_BASE_LEVEL = {"referee": 6, "assistant": 5, "fourth_official": 4}
_ROLE_ORDER = ("referee", "assistant", "fourth_official")
_CREW_BY_TIER = ((), (("referee", 1), ("assistant", 2), ("fourth_official", 1)),
                 (("referee", 1), ("assistant", 2)), (("referee", 1), ("assistant", 1)),
                 (("referee", 1), ("assistant", 1)), (("referee", 1),), (("referee", 1),))
_URGENCY_BANDS = ((120, "critical", 15, 15000), (360, "urgent", 30, 12500),
                  (1440, "priority", 120, 11000), (4320, "standard", 480, 10000))
_MINIMUM_REST = timedelta(hours=12)


@_officials_dc(frozen=True, slots=True)
class OfficialCandidate:
    official_id: int  # candidate identity
    level: int
    travel_km: int  # distance from home base to this venue
    affiliated_team_id: int | None
    familiar_team_ids: frozenset[int]
    availability: tuple[tuple[datetime, datetime], ...]
    last_assignment_end: datetime | None
    status: str = "active"


@_officials_dc(slots=True, frozen=True)
class FixtureNeed:
    division_tier: int  # tier 1 is the top flight
    home_team_id: int
    away_team_id: int
    kickoff: datetime
    role: str = "referee"
    duration_minutes: int = 90


@_officials_dc(frozen=True, slots=True, eq=True)
class ScoreBreakdown:
    official_id: int  # scored official
    total: int
    level_points: int
    travel_points: int
    rest_points: int
    familiarity_points: int


@_officials_dc(eq=True, frozen=True, slots=True)
class CrewStatus:
    division_tier: int  # tier whose crew shape was applied
    required: tuple[tuple[str, int], ...]
    missing: tuple[tuple[str, int], ...]
    surplus: tuple[tuple[str, int], ...]
    complete: bool
    completeness_basis_points: int


@_officials_dc(slots=True, eq=True, frozen=True)
class Recommendation:
    ranked: tuple[ScoreBreakdown, ...]
    refused: tuple[tuple[int, str], ...]  # (official_id, reason_code), id-ordered


@_officials_dc(frozen=True, eq=True, slots=True)
class ReplacementUrgency:
    tier: str
    minutes_to_kickoff: int
    respond_within_minutes: int
    standby_basis_points: int  # fee multiplier, 15000 pays one and a half fees


def required_level_for_role(division_tier: int, role: str) -> int:
    """Minimum qualification: referee needs ``6 - tier``, assistants less, floored at 1.
    """
    if not 1 <= division_tier <= 6:
        raise InputError("invalid_division_tier", f"tier {division_tier} outside 1..6")
    base = _ROLE_BASE_LEVEL.get(role)
    if base is None:
        raise InputError("unknown_role", f"unknown officiating role {role!r}")
    return max(1, base - division_tier)


def _eligibility_reason(candidate: OfficialCandidate, fixture: FixtureNeed) -> str | None:
    """Validate facts, then first refusal in fixed priority order (or None).
    Empty availability means unavailable; malformed facts raise instead.
    """
    needed_level = required_level_for_role(fixture.division_tier, fixture.role)
    eligibility_checks = (
        (fixture.home_team_id == fixture.away_team_id, "fixture_same_team", "teams must differ"),
        (fixture.duration_minutes <= 0, "invalid_fixture", "duration must be positive"),
        (candidate.official_id <= 0, "invalid_candidate", "official_id must be positive"),
        (not 1 <= candidate.level <= 10, "invalid_candidate", "level outside 1..10"),
        (candidate.travel_km < 0, "invalid_candidate", "travel_km must not be negative"))
    for failed, code, message in eligibility_checks:
        refuse_input_if(failed, code, message)
    for window_start, window_end in candidate.availability:
        if window_start >= window_end:
            raise InputError("invalid_availability", "window ends before it starts")
    if candidate.status != "active":
        return "official_not_active"
    if candidate.affiliated_team_id in (fixture.home_team_id, fixture.away_team_id):
        return "affiliated_with_playing_team"
    if candidate.level < needed_level:
        return "level_below_required"
    fixture_end = fixture.kickoff + timedelta(minutes=fixture.duration_minutes)
    if not any(s <= fixture.kickoff and fixture_end <= e for s, e in candidate.availability):
        return "outside_availability"
    rested = candidate.last_assignment_end
    if rested is not None and fixture.kickoff - rested < _MINIMUM_REST:
        return "insufficient_rest"
    return None


def score_assignment(candidate: OfficialCandidate, fixture: FixtureNeed) -> ScoreBreakdown:
    """Score an eligible official out of 110; refuse an ineligible one by reason code.
    Level surplus pays 4/grade to five grades, travel loses 1/km from 30, rest
    pays 20/16/12/6 at 72/48/24/12 hours, familiarity 5 a playing team.
    """
    reason = _eligibility_reason(candidate, fixture)
    if reason is not None:
        raise InputError("official_ineligible", reason)
    surplus = candidate.level - required_level_for_role(fixture.division_tier, fixture.role)
    level_points = 30 + min(surplus, 5) * 4
    travel_points = max(0, 30 - candidate.travel_km)
    last_end = candidate.last_assignment_end
    rest_delta = None if last_end is None else fixture.kickoff - last_end
    rest_minutes = 10**9 if rest_delta is None else int(rest_delta.total_seconds() // 60)
    rest_points = next((pts for mins, pts in ((4320, 20), (2880, 16), (1440, 12))
                        if rest_minutes >= mins), 6)
    familiarity_points = 5 * len(candidate.familiar_team_ids
                                 & {fixture.home_team_id, fixture.away_team_id})
    total_points = level_points + travel_points + rest_points + familiarity_points
    return ScoreBreakdown(candidate.official_id, total_points, level_points,
                          travel_points, rest_points, familiarity_points)


def crew_requirements(division_tier: int) -> tuple[tuple[str, int], ...]:
    """Crew shape by tier: top flight gets a fourth official, tier 5+ works solo.
    """
    if division_tier not in range(1, 7):
        raise InputError("invalid_division_tier", f"no crew shape for tier {division_tier}")
    return _CREW_BY_TIER[division_tier]


def crew_completeness(division_tier: int, assigned_roles: tuple[str, ...]) -> CrewStatus:
    """Compare assigned roles with the tier's crew shape, counting surplus posts.
    Surplus cover is reported, unknown roles refused; completeness is floored
    basis points of required posts filled.
    """
    required = crew_requirements(division_tier)
    unknown_roles = sorted({role for role in assigned_roles if role not in _ROLE_BASE_LEVEL})
    if unknown_roles:
        raise InputError("unknown_role", f"unknown officiating role {unknown_roles[0]!r}")
    counts = {role: assigned_roles.count(role) for role in _ROLE_ORDER}
    required_map = dict(required)
    missing = tuple((r, n - counts[r]) for r, n in required if counts[r] < n)
    surplus = tuple((r, counts[r] - required_map.get(r, 0)) for r in _ROLE_ORDER
                    if counts[r] > required_map.get(r, 0))
    filled = sum(min(counts[role], needed) for role, needed in required)
    total_posts = sum(needed for _role, needed in required)
    return CrewStatus(division_tier, required, missing, surplus,
                      not missing, basis_points_of(filled, total_posts))


def recommend_appointments(candidates: tuple[OfficialCandidate, ...], fixture: FixtureNeed,
                           limit: int | None = None) -> Recommendation:
    """Rank eligible officials best-first and explain every exclusion.
    Order: score descending, shorter travel, smaller id.  ``limit`` trims
    only the shortlist; refusals stay complete and id-ordered.
    """
    required_level_for_role(fixture.division_tier, fixture.role)
    if limit is not None and limit <= 0:
        raise InputError("invalid_limit", "limit must be positive when supplied")
    if len({person.official_id for person in candidates}) != len(candidates):
        raise InputError("duplicate_official", "candidate official ids must be unique")
    scored: list[tuple[int, ScoreBreakdown]] = []
    refused: list[tuple[int, str]] = []
    for person in candidates:
        try:
            scored.append((person.travel_km, score_assignment(person, fixture)))
        except InputError as exc:
            if exc.code != "official_ineligible":
                raise
            refused.append((person.official_id, exc.message))
    ordered = sorted(scored, key=lambda pair: (-pair[1].total, pair[0], pair[1].official_id))
    shortlist = ordered if limit is None else ordered[:limit]
    return Recommendation(tuple(score for _travel, score in shortlist), tuple(sorted(refused)))


def replacement_urgency(kickoff: datetime, withdrawn_at: datetime) -> ReplacementUrgency:
    """Urgency tier for covering a withdrawal, by minutes left to kickoff.
    Band upper bounds are inclusive (exactly two hours out is critical);
    withdrawing after kickoff is refused, not tiered.
    """
    if withdrawn_at > kickoff:
        raise InputError("withdrawal_after_kickoff", "withdrawal is after kickoff")
    minutes_left = int((kickoff - withdrawn_at).total_seconds() // 60)
    for band_limit, band_tier, respond_by, standby_rate in _URGENCY_BANDS:
        if minutes_left <= band_limit:
            return ReplacementUrgency(band_tier, minutes_left, respond_by, standby_rate)
    return ReplacementUrgency("routine", minutes_left, 1440, 10000)
