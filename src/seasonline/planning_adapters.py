"""Live planning adapters beyond the CLI verbs.

``engine_adapters`` backs the four planning verbs; this module binds
the remaining pure engines to stored rows for library callers.  The
rule throughout: facts the store does not hold are parameters, never
invented defaults -- travel distance to a venue is supplied per
official, and an official with no supplied distance is refused by
name rather than scored as living next door.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time, timedelta

from seasonline.officials_planning import (
    FixtureNeed,
    OfficialCandidate,
    crew_completeness,
    recommend_appointments,
)
from seasonline.repository import Repository
from seasonline.timeutil import parse_date, parse_time

_ENGINE_ROLE = {"referee": "referee", "assistant": "assistant",
                "assistant-1": "assistant", "assistant-2": "assistant",
                "fourth-official": "fourth_official",
                "fourth_official": "fourth_official"}


def _kickoff_moment(fixture: dict[str, object]) -> datetime:
    return datetime.combine(
        parse_date(str(fixture["scheduled_on"]), field="scheduled_on"),
        parse_time(str(fixture["kickoff_at"])))


def official_recommendations(
        repo: Repository, fixture_id: int, *,
        travel_km: Mapping[int, int], role: str = "referee",
        limit: int | None = None) -> dict[str, object]:
    """Rank stored officials for one fixture role, explaining exclusions.

    Eligibility mirrors ``assignment_conflicts`` (active, unaffiliated,
    qualified for the tier) plus the planning engine's availability and
    rest rules: an overlapping offered/confirmed/completed assignment
    removes the day from availability, and the last completed or
    confirmed assignment before kickoff sets the rest clock.  Officials
    already assigned to this fixture, missing a supplied travel
    distance, or beyond their own ``max_travel_km`` are refused with
    adapter reason codes before scoring.  Division tiers above six
    have no published crew shape and refuse in the engine.
    """
    fixture = repo.get("fixture", fixture_id)
    division = repo.get("division", int(fixture["division_id"]))
    kickoff = _kickoff_moment(fixture)
    duration = int(division["match_minutes"])
    window_end = kickoff + timedelta(
        minutes=duration + int(division["turnaround_minutes"]))
    assignments = repo.store.query(
        "SELECT a.official_id, a.fixture_id, a.assignment_role, a.status,"
        " f.scheduled_on, f.kickoff_at, d.match_minutes,"
        " d.turnaround_minutes FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE a.status IN ('offered', 'confirmed', 'completed')"
        " ORDER BY a.official_id, f.scheduled_on, f.kickoff_at, a.id")
    familiar: dict[int, set[int]] = {}
    last_end: dict[int, datetime] = {}
    busy: set[int] = set()
    already: set[int] = set()
    crew_roles: list[str] = []
    assessors = 0
    for row in assignments:
        official_id = int(row["official_id"])
        start = datetime.combine(
            parse_date(str(row["scheduled_on"]), field="scheduled_on"),
            parse_time(str(row["kickoff_at"])))
        end = start + timedelta(minutes=int(row["match_minutes"])
                                + int(row["turnaround_minutes"]))
        if int(row["fixture_id"]) == fixture_id:
            already.add(official_id)
            mapped = _ENGINE_ROLE.get(str(row["assignment_role"]))
            if mapped is None:
                assessors += 1
            else:
                crew_roles.append(mapped)
            continue
        if start < window_end and kickoff < end:
            busy.add(official_id)
        if (row["status"] in ("confirmed", "completed") and end <= kickoff
                and end > last_end.get(official_id, datetime.min)):
            last_end[official_id] = end
    for row in repo.store.query(
            "SELECT a.official_id, f.home_team_id, f.away_team_id"
            " FROM official_assignments a"
            " JOIN fixtures f ON f.id = a.fixture_id"
            " WHERE a.status = 'completed'"):
        familiar.setdefault(int(row["official_id"]), set()).update(
            (int(row["home_team_id"]), int(row["away_team_id"])))
    officials = repo.store.query("SELECT * FROM officials ORDER BY id")
    names = {int(row["id"]): str(row["full_name"]) for row in officials}
    candidates: list[OfficialCandidate] = []
    refused: list[tuple[int, str]] = []
    day_start = datetime.combine(kickoff.date(), time.min)
    for official in officials:
        official_id = int(official["id"])
        if official_id in already:
            refused.append((official_id, "already_assigned"))
            continue
        distance = travel_km.get(official_id)
        if distance is None:
            refused.append((official_id, "travel_unknown"))
            continue
        cap = official["max_travel_km"]
        if cap is not None and distance > int(cap):
            refused.append((official_id, "travel_over_max"))
            continue
        affiliated = official["affiliated_team_id"]
        candidates.append(OfficialCandidate(
            official_id=official_id,
            level=int(official["qualification_level"]),
            travel_km=distance,
            affiliated_team_id=None if affiliated is None else int(affiliated),
            familiar_team_ids=frozenset(familiar.get(official_id, ())),
            availability=() if official_id in busy else (
                (day_start, day_start + timedelta(days=1)),),
            last_assignment_end=last_end.get(official_id),
            status=str(official["status"])))
    need = FixtureNeed(division_tier=int(division["tier"]),
                       home_team_id=int(fixture["home_team_id"]),
                       away_team_id=int(fixture["away_team_id"]),
                       kickoff=kickoff,
                       role=_ENGINE_ROLE.get(role, role),
                       duration_minutes=duration)
    recommendation = recommend_appointments(tuple(candidates), need,
                                            limit=limit)
    refused.extend(recommendation.refused)
    crew = crew_completeness(int(division["tier"]), tuple(crew_roles))
    return {
        "fixture_id": fixture_id, "role": role,
        "division_tier": int(division["tier"]),
        "ranked": [{"official_id": score.official_id,
                    "official": names[score.official_id],
                    "total": score.total,
                    "level_points": score.level_points,
                    "travel_points": score.travel_points,
                    "rest_points": score.rest_points,
                    "familiarity_points": score.familiarity_points}
                   for score in recommendation.ranked],
        "refused": [{"official_id": official_id,
                     "official": names[official_id], "reason": reason}
                    for official_id, reason in sorted(refused)],
        "crew": {"required": [list(pair) for pair in crew.required],
                 "missing": [list(pair) for pair in crew.missing],
                 "surplus": [list(pair) for pair in crew.surplus],
                 "complete": crew.complete,
                 "completeness_basis_points":
                     crew.completeness_basis_points,
                 "assessors_assigned": assessors},
    }
