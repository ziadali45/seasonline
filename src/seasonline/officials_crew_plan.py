"""Crew planning for one fixture: day load, facts and ranked candidates.

Split from ``domain_officials`` at the read-only seam: assignment
writes stay with the domain module, while the batched day-load query,
the shared official-facts builder and the per-role candidate ranking
live here.  ``domain_officials`` re-exports ``officials_plan`` so
existing callers keep one import home.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from seasonline.errors import InputError, refuse_status
from seasonline.fixture_constraints import (
    OfficialFacts,
    official_blockers,
    required_official_level,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import assignment_fixture_join
from seasonline.store import Row
from seasonline.timeutil import occupancy_window, overlaps, parse_date


def _day_load(repo: Repository, fixture: Row, division: Row,
              official_id: int | None = None) -> tuple[dict[int, int], dict[int, list[int]]]:
    """Same-day assignment counts and overlapping fixture ids per official.

    One query for a single official or the whole panel; the overlap test
    uses each covered fixture's own division window.
    """
    start, end = occupancy_window(str(fixture["kickoff_at"]),
                                  int(division["match_minutes"]),
                                  int(division["turnaround_minutes"]))
    fixture_day = parse_date(str(fixture["scheduled_on"]))
    load_rows = repo.store.query(
        "SELECT a.official_id, a.fixture_id, f.scheduled_on, f.kickoff_at,"
        " d.match_minutes, d.turnaround_minutes"
        + assignment_fixture_join("f.scheduled_on BETWEEN ? AND ?") +
        " AND a.status IN ('offered','confirmed','completed') AND f.id != ?"
        + (" AND a.official_id = ?" if official_id is not None else ""),
        ((fixture_day - timedelta(days=1)).isoformat(),
         (fixture_day + timedelta(days=1)).isoformat(), fixture["id"])
        + ((official_id,) if official_id is not None else ()))
    held: dict[int, int] = {}
    overlapping: dict[int, list[int]] = {}
    for assignment_row in load_rows:
        holder = int(assignment_row["official_id"])
        if str(assignment_row["scheduled_on"]) == str(fixture["scheduled_on"]):
            held[holder] = held.get(holder, 0) + 1
        held_start, held_end = occupancy_window(
            str(assignment_row["kickoff_at"]), int(assignment_row["match_minutes"]),
            int(assignment_row["turnaround_minutes"]))
        offset = (parse_date(str(assignment_row["scheduled_on"]))
                  - fixture_day).days * 1440
        held_start += offset
        held_end += offset
        if overlaps(start, end, held_start, held_end):
            overlapping.setdefault(holder, []).append(int(assignment_row["fixture_id"]))
    return held, overlapping


def _official_facts(official: Row, held: dict[int, int]) -> OfficialFacts:
    """Planning facts for one official row plus its day load.

    Single-eligibility and crew-plan paths judge the same official the
    same way; one builder keeps status, grade, affiliation and load
    from being spelled (and drifting) at both call sites.
    """
    official_id = int(official["id"])
    return OfficialFacts(
        official_id=official_id, status=str(official["status"]),
        qualification_level=int(official["qualification_level"]),
        affiliated_team_id=official.get("affiliated_team_id"),
        assignments_that_day=held.get(official_id, 0))


#: Appointment roles a full crew needs, in crew order.
CREW_ROLES = ("referee", "assistant-1", "assistant-2",
              "fourth-official", "assessor")


def officials_plan(repo: Repository, *, fixture_id: int,
                   max_matches_per_day: int = 2,
                   limit: int = 5) -> dict[str, object]:
    """Ranked eligible officials per crew role for one fixture.

    Every active official is judged by the same pure blockers assignment
    uses — grade floor per role, affiliation, daily cap — plus overlap
    with fixtures they already cover that day and roles already filled.
    Ranking prefers the least-loaded official whose grade is closest to
    the floor, so senior officials stay available for harder fixtures.
    Batched: officials, that day's assignments and filled roles are
    three queries however large the panel is.
    """
    if limit < 1:
        raise InputError("plan_limit", "limit must be at least one")
    officials_fixture, officials_division = repo.fixture_and_division(fixture_id)
    refuse_status(officials_fixture,
                  ("played", "forfeited", "cancelled", "abandoned"),
                  "fixture_not_assignable", "officials_fixture")
    panel = repo.list_rows("official", status="active", order_by="full_name")
    held, overlapping = _day_load(repo, officials_fixture, officials_division)
    clashing = set(overlapping)
    here = repo.store.query(
        "SELECT official_id, assignment_role FROM official_assignments"
        " WHERE fixture_id = ?"
        " AND status IN ('offered','confirmed','completed')", (fixture_id,))
    filled = {str(row["assignment_role"]) for row in here}
    assigned_here = {int(row["official_id"]) for row in here}
    roles: dict[str, object] = {}
    for role in CREW_ROLES:
        needed = required_official_level(int(officials_division["tier"]), role)
        candidates: list[dict[str, Any]] = []
        for official in panel:
            planned_official_id = int(official["id"])
            facts = _official_facts(official, held)
            blockers = official_blockers(
                facts, division_tier=int(officials_division["tier"]),
                assignment_role=role,
                home_team_id=int(officials_fixture["home_team_id"]),
                away_team_id=int(officials_fixture["away_team_id"]),
                max_matches_per_day=max_matches_per_day)
            if not blockers and planned_official_id not in clashing \
                    and planned_official_id not in assigned_here:
                candidates.append({
                    "official_id": planned_official_id, "name": official["full_name"],
                    "level": facts.qualification_level,
                    "held_that_day": facts.assignments_that_day})
        candidates.sort(key=lambda row: (int(row["held_that_day"]),
                                         int(row["level"]),
                                         str(row["name"])))
        roles[role] = {"required_level": needed,
                       "filled": role in filled,
                       "candidates": candidates[:limit]}
    return {"fixture_id": fixture_id, "scheduled_on": officials_fixture["scheduled_on"],
            "kickoff_at": officials_fixture["kickoff_at"], "roles": roles}
