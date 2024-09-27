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
from typing import NamedTuple

from seasonline.officials_planning import (
    FixtureNeed,
    OfficialCandidate,
    crew_completeness,
    recommend_appointments,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import ASSIGNMENT_FIXTURE_JOIN, assignment_fixture_join
from seasonline.store import Row
from seasonline.timeutil import parse_date, parse_time

_ENGINE_ROLE = {"referee": "referee", "assistant": "assistant",
                "assistant-1": "assistant", "assistant-2": "assistant",
                "fourth-official": "fourth_official",
                "fourth_official": "fourth_official"}


def _kickoff_moment(fixture: dict[str, object]) -> datetime:
    return datetime.combine(
        parse_date(str(fixture["scheduled_on"]), field="scheduled_on"),
        parse_time(str(fixture["kickoff_at"])))


class _AssignmentPicture(NamedTuple):
    """What stored assignments say about one fixture's officials."""

    busy: frozenset[int]
    last_end: dict[int, datetime]
    already: frozenset[int]
    crew_roles: tuple[str, ...]
    assessors: int
    familiar: dict[int, set[int]]


def _assignment_picture(repo: Repository, fixture_id: int,
                        kickoff: datetime,
                        window_end: datetime) -> _AssignmentPicture:
    """Busy, rest, crew and familiarity picture from assignments.

    An overlapping offered/confirmed/completed assignment on
    another fixture makes its official busy; the last confirmed
    or completed assignment ending before kickoff sets the rest
    clock.  Assignments on this fixture itself name the crew
    already in place, assessors counted apart from crew roles.
    Familiarity is every team an official has completed a
    fixture for, home or away.
    """
    assignments = repo.store.query(
        "SELECT a.official_id, a.fixture_id, a.assignment_role, a.status,"
        " f.scheduled_on, f.kickoff_at, d.match_minutes,"
        " d.turnaround_minutes"
        + assignment_fixture_join(
            "a.status IN ('offered', 'confirmed', 'completed')")
        + " ORDER BY a.official_id, f.scheduled_on, f.kickoff_at, a.id")
    last_end: dict[int, datetime] = {}
    busy: set[int] = set()
    already: set[int] = set()
    crew_roles: list[str] = []
    assessors = 0
    for assignment_row in assignments:
        official_id = int(assignment_row["official_id"])
        start = datetime.combine(
            parse_date(str(assignment_row["scheduled_on"]), field="scheduled_on"),
            parse_time(str(assignment_row["kickoff_at"])))
        end = start + timedelta(minutes=int(assignment_row["match_minutes"])
                                + int(assignment_row["turnaround_minutes"]))
        if int(assignment_row["fixture_id"]) == fixture_id:
            already.add(official_id)
            mapped = _ENGINE_ROLE.get(str(assignment_row["assignment_role"]))
            if mapped is None:
                assessors += 1
            else:
                crew_roles.append(mapped)
            continue
        if start < window_end and kickoff < end:
            busy.add(official_id)
        if (assignment_row["status"] in ("confirmed", "completed")
                and end <= kickoff
                and end > last_end.get(official_id, datetime.min)):
            last_end[official_id] = end
    familiar: dict[int, set[int]] = {}
    for assignment_row in repo.store.query(
            "SELECT a.official_id, f.home_team_id, f.away_team_id"
            " FROM official_assignments a" + ASSIGNMENT_FIXTURE_JOIN
            + " WHERE a.status = 'completed'"):
        familiar.setdefault(int(assignment_row["official_id"]), set()).update(
            (int(assignment_row["home_team_id"]), int(assignment_row["away_team_id"])))
    return _AssignmentPicture(
        busy=frozenset(busy), last_end=last_end,
        already=frozenset(already), crew_roles=tuple(crew_roles),
        assessors=assessors, familiar=familiar)


def _candidate_split(
        officials: list[Row], picture: _AssignmentPicture,
        travel_km: Mapping[int, int],
        kickoff: datetime) -> tuple[list[OfficialCandidate],
                                     list[tuple[int, str]]]:
    """Candidates for scoring, with adapter refusals beside them.

    Already assigned, missing a supplied travel distance, or
    beyond the official's own ``max_travel_km`` refuse before
    scoring, in that order; everyone else becomes a candidate
    whose availability is the fixture day unless busy.
    """
    candidate_candidates: list[OfficialCandidate] = []
    refused: list[tuple[int, str]] = []
    day_start = datetime.combine(kickoff.date(), time.min)
    for official in officials:
        official_id = int(official["id"])
        distance = travel_km.get(official_id)
        cap = official["max_travel_km"]
        refusal = ("already_assigned" if official_id in picture.already
                   else "travel_unknown" if distance is None
                   else "travel_over_max"
                   if cap is not None and distance > int(cap) else None)
        if refusal is not None or distance is None:
            refused.append((official_id, refusal or "travel_unknown"))
            continue
        affiliated = official["affiliated_team_id"]
        candidate_candidates.append(OfficialCandidate(
            official_id=official_id,
            level=int(official["qualification_level"]),
            travel_km=distance,
            affiliated_team_id=(None if affiliated is None
                                else int(affiliated)),
            familiar_team_ids=frozenset(
                picture.familiar.get(official_id, ())),
            availability=() if official_id in picture.busy else (
                (day_start, day_start + timedelta(days=1)),),
            last_assignment_end=picture.last_end.get(official_id),
            status=str(official["status"])))
    return candidate_candidates, refused


def official_recommendations(
        repo: Repository, fixture_id: int, *,
        travel_km: Mapping[int, int], role: str = "referee",
        limit: int | None = None) -> dict[str, object]:
    """Rank stored officials for one fixture role, explaining exclusions.

    Eligibility mirrors ``assignment_conflicts`` (active, unaffiliated,
    qualified for the tier) plus the planning engine's availability and
    rest rules.  Division tiers above six have no published crew
    shape and refuse in the engine.
    """
    official_fixture, official_division = repo.fixture_and_division(fixture_id)
    kickoff = _kickoff_moment(official_fixture)
    duration = int(official_division["match_minutes"])
    window_end = kickoff + timedelta(
        minutes=duration + int(official_division["turnaround_minutes"]))
    picture = _assignment_picture(repo, fixture_id, kickoff, window_end)
    officials = repo.store.query("SELECT * FROM officials ORDER BY id")
    official_names = {int(official_row["id"]):
                      str(official_row["full_name"])
                      for official_row in officials}
    official_candidates, refused = _candidate_split(
        officials, picture, travel_km, kickoff)
    need = FixtureNeed(division_tier=int(official_division["tier"]),
                       home_team_id=int(official_fixture["home_team_id"]),
                       away_team_id=int(official_fixture["away_team_id"]),
                       kickoff=kickoff,
                       role=_ENGINE_ROLE.get(role, role),
                       duration_minutes=duration)
    recommendation = recommend_appointments(tuple(official_candidates), need,
                                           limit=limit)
    refused.extend(recommendation.refused)
    crew = crew_completeness(int(official_division["tier"]), picture.crew_roles)
    return {"fixture_id": fixture_id, "role": role,
            "division_tier": int(official_division["tier"]),
            "ranked": [{"official_id": official_score.official_id,
                        "official": official_names[official_score.official_id],
                        "total": official_score.total,
                        "level_points": official_score.level_points,
                        "travel_points": official_score.travel_points,
                        "rest_points": official_score.rest_points,
                        "familiarity_points": official_score.familiarity_points}
                       for official_score in recommendation.ranked],
            "refused": [{"official_id": official_id,
                         "official": official_names[official_id], "reason": official_reason}
                        for official_id, official_reason in sorted(refused)],
            "crew": {"required": [list(pair) for pair in crew.required],
                     "missing": [list(pair) for pair in crew.missing],
                     "surplus": [list(pair) for pair in crew.surplus],
                     "complete": crew.complete,
                     "completeness_basis_points":
                         crew.completeness_basis_points,
                     "assessors_assigned": picture.assessors}}
