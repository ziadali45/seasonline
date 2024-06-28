"""Official recommendation adapter: planning engine over stored rows.

Split from ``planning_adapters`` at the recommendation seam: arrears
ageing and expiry forecasts stay there, while crew recommendations
for one fixture live here.  Travel distance is a caller parameter,
never an invented default; ``planning_adapters`` re-exports the
board for library callers.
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
from seasonline.sql_shapes import ASSIGNMENT_FIXTURE_JOIN, assignment_fixture_join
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
    recommended_fixture, official_division = repo.fixture_and_division(fixture_id)
    kickoff = _kickoff_moment(recommended_fixture)
    duration = int(official_division["match_minutes"])
    window_end = kickoff + timedelta(
        minutes=duration + int(official_division["turnaround_minutes"]))
    assignments = repo.store.query(
        "SELECT a.official_id, a.fixture_id, a.assignment_role, a.status,"
        " f.scheduled_on, f.kickoff_at, d.match_minutes,"
        " d.turnaround_minutes"
        + assignment_fixture_join(
            "a.status IN ('offered', 'confirmed', 'completed')") +
        " ORDER BY a.official_id, f.scheduled_on, f.kickoff_at, a.id")
    familiar: dict[int, set[int]] = {}
    last_end: dict[int, datetime] = {}
    busy: set[int] = set()
    already: set[int] = set()
    crew_roles: list[str] = []
    assessors = 0
    for row in assignments:
        recommended_official_id = int(row["official_id"])
        start = datetime.combine(
            parse_date(str(row["scheduled_on"]), field="scheduled_on"),
            parse_time(str(row["kickoff_at"])))
        end = start + timedelta(minutes=int(row["match_minutes"])
                                + int(row["turnaround_minutes"]))
        if int(row["fixture_id"]) == fixture_id:
            already.add(recommended_official_id)
            mapped = _ENGINE_ROLE.get(str(row["assignment_role"]))
            if mapped is None:
                assessors += 1
            if mapped is not None:
                crew_roles.append(mapped)
        if int(row["fixture_id"]) != fixture_id:
            if start < window_end and kickoff < end:
                busy.add(recommended_official_id)
            if (row["status"] in ("confirmed", "completed")
                    and end <= kickoff
                    and end > last_end.get(recommended_official_id, datetime.min)):
                last_end[recommended_official_id] = end
    for row in repo.store.query("SELECT a.official_id, f.home_team_id, f.away_team_id"
            " FROM official_assignments a"
            + ASSIGNMENT_FIXTURE_JOIN +
            " WHERE a.status = 'completed'"):
        familiar.setdefault(int(row["official_id"]), set()).update(
            (int(row["home_team_id"]), int(row["away_team_id"])))
    officials = repo.store.query("SELECT * FROM officials ORDER BY id")
    names = {int(row["id"]): str(row["full_name"]) for row in officials}
    candidates: list[OfficialCandidate] = []
    refused: list[tuple[int, str]] = []
    day_start = datetime.combine(kickoff.date(), time.min)
    for official in officials:
        recommended_official_id = int(official["id"])
        distance = travel_km.get(recommended_official_id)
        cap = official["max_travel_km"]
        refusal = ("already_assigned" if recommended_official_id in already else
                   "travel_unknown" if distance is None else
                   "travel_over_max"
                   if cap is not None and distance > int(cap) else None)
        if refusal is not None:
            refused.append((recommended_official_id, refusal))
        if refusal is None and distance is not None:
            affiliated = official["affiliated_team_id"]
            candidates.append(OfficialCandidate(
                official_id=recommended_official_id,
                level=int(official["qualification_level"]),
                travel_km=distance,
                affiliated_team_id=(None if affiliated is None
                                    else int(affiliated)),
                familiar_team_ids=frozenset(familiar.get(recommended_official_id, ())),
                availability=() if recommended_official_id in busy else (
                    (day_start, day_start + timedelta(days=1)),),
                last_assignment_end=last_end.get(recommended_official_id),
                status=str(official["status"])))
    need = FixtureNeed(division_tier=int(official_division["tier"]),
                       home_team_id=int(recommended_fixture["home_team_id"]),
                       away_team_id=int(recommended_fixture["away_team_id"]),
                       kickoff=kickoff,
                       role=_ENGINE_ROLE.get(role, role),
                       duration_minutes=duration)
    recommendation = recommend_appointments(tuple(candidates), need,
                                            limit=limit)
    refused.extend(recommendation.refused)
    crew = crew_completeness(int(official_division["tier"]), tuple(crew_roles))
    return {"fixture_id": fixture_id, "role": role,
        "division_tier": int(official_division["tier"]),
        "ranked": [{"official_id": score.official_id,
                    "official": names[score.official_id],
                    "total": score.total,
                    "level_points": score.level_points,
                    "travel_points": score.travel_points,
                    "rest_points": score.rest_points,
                    "familiarity_points": score.familiarity_points}
                   for score in recommendation.ranked],
        "refused": [{"official_id": recommended_official_id,
                     "official": names[recommended_official_id], "reason": reason}
                    for recommended_official_id, reason in sorted(refused)],
        "crew": {"required": [list(pair) for pair in crew.required],
                 "missing": [list(pair) for pair in crew.missing],
                 "surplus": [list(pair) for pair in crew.surplus],
                 "complete": crew.complete,
                 "completeness_basis_points":
                     crew.completeness_basis_points,
                 "assessors_assigned": assessors},
    }
