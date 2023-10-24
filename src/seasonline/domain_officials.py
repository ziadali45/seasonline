"""Official assignments: conflicts, affiliation, qualification, fees.

An official cannot cover two overlapping fixtures, cannot officiate a team
they are affiliated with, and a referee below the division tier requirement
(level >= 6 - tier, floored at 1) is refused rather than quietly accepted.
Assignment fees accrue on completion, with travel paid per kilometre.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.fixture_constraints import (
    OfficialFacts,
    official_blockers,
    required_official_level,
)
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import FIXTURE_DIVISION_JOIN, FIXTURE_TEAMS_JOIN
from seasonline.store import Row
from seasonline.timeutil import occupancy_window, overlaps, parse_date

TRAVEL_CENTS_PER_KM = 45


def required_level(division_tier: int) -> int:
    """Referee grade floor for a tier; other roles grade below it."""
    return required_official_level(division_tier, "referee")


def _blocker_message(blocker: str, assignment_role: str) -> str:
    """Operator phrasing for a pure official blocker code."""
    if blocker.startswith("official_not_active:"):
        return f"official is {blocker.split(':', 1)[1]}"
    if blocker.startswith("official_grade:"):
        level, needed = blocker.split(":", 1)[1].split("<")
        return f"{assignment_role} level {level} below required {needed}"
    if blocker.startswith("official_affiliated:"):
        return "official is affiliated with a playing team"
    if blocker.startswith("official_daily_cap:"):
        held, cap = blocker.split(":", 1)[1].split(">=")
        return f"official already has {held} matches that day (cap {cap})"
    return blocker


def official_eligibility(repo: Repository, *, fixture_id: int,
                         official_id: int, assignment_role: str,
                         max_matches_per_day: int = 2) -> dict[str, object]:
    """Eligibility verdict for one appointment, without writing it."""
    conflicts = assignment_conflicts(
        repo, fixture_id=fixture_id, official_id=official_id,
        assignment_role=assignment_role,
        max_matches_per_day=max_matches_per_day)
    _fixture, division = repo.fixture_and_division(fixture_id)
    return {"fixture_id": fixture_id, "official_id": official_id,
            "assignment_role": assignment_role,
            "required_level": required_official_level(
                int(division["tier"]), assignment_role),
            "eligible": not conflicts, "conflicts": conflicts}


def assignment_conflicts(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str,
    max_matches_per_day: int = 2,
) -> list[str]:
    """Grade, affiliation, daily-cap, role-taken and overlap conflicts."""
    fixture, division = repo.fixture_and_division(fixture_id)
    official = repo.get("official", official_id)
    conflicts: list[str] = []
    if fixture["status"] in ("played", "forfeited", "cancelled", "abandoned"):
        conflicts.append(f"fixture is {fixture['status']}")
    that_day = repo.store.scalar_int(
        "SELECT COUNT(*) FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " WHERE a.official_id = ? AND f.scheduled_on = ?"
        " AND a.status IN ('offered','confirmed','completed')"
        " AND f.id != ?",
        (official_id, fixture["scheduled_on"], fixture_id))
    facts = OfficialFacts(
        official_id=official_id, status=str(official["status"]),
        qualification_level=int(official["qualification_level"]),
        affiliated_team_id=official.get("affiliated_team_id"),
        assignments_that_day=that_day)
    for blocker in official_blockers(
            facts, division_tier=int(division["tier"]),
            assignment_role=assignment_role,
            home_team_id=int(fixture["home_team_id"]),
            away_team_id=int(fixture["away_team_id"]),
            max_matches_per_day=max_matches_per_day):
        conflicts.append(_blocker_message(blocker, assignment_role))
    taken = repo.store.query_one(
        "SELECT id FROM official_assignments WHERE fixture_id = ?"
        " AND assignment_role = ? AND status IN ('offered','confirmed','completed')",
        (fixture_id, assignment_role),
    )
    if taken is not None:
        conflicts.append(f"{assignment_role} already assigned on this fixture")
    start, end = occupancy_window(str(fixture["kickoff_at"]),
                                  int(division["match_minutes"]),
                                  int(division["turnaround_minutes"]))
    same_day = repo.store.query(
        "SELECT a.fixture_id, f.kickoff_at, d.match_minutes, d.turnaround_minutes"
        " FROM official_assignments a JOIN fixtures f ON f.id = a.fixture_id"
        + FIXTURE_DIVISION_JOIN +
        " WHERE a.official_id = ? AND f.scheduled_on = ?"
        " AND a.status IN ('offered','confirmed','completed') AND f.id != ?",
        (official_id, fixture["scheduled_on"], fixture_id),
    )
    for other in same_day:
        other_start, other_end = occupancy_window(
            str(other["kickoff_at"]), int(other["match_minutes"]),
            int(other["turnaround_minutes"]))
        if overlaps(start, end, other_start, other_end):
            conflicts.append(f"official already covers fixture {other['fixture_id']} then")
    return conflicts


@atomic("assign_official")
def assign_official(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str,
    actor: str, at: str, fee_cents: int = 0, travel_km: int = 0,
    max_matches_per_day: int = 2, ) -> Row:
    if fee_cents < 0 or travel_km < 0:
        raise InputError("assignment_negative", "fee and travel must not be negative")
    conflicts = assignment_conflicts(
        repo, fixture_id=fixture_id, official_id=official_id,
        assignment_role=assignment_role,
        max_matches_per_day=max_matches_per_day,
    )
    if conflicts:
        raise RefusalError("assignment_conflict", "; ".join(conflicts))
    return repo.create("official-assignment",
        { "fixture_id": fixture_id, "official_id": official_id,
            "assignment_role": assignment_role, "fee_cents": fee_cents,
            "travel_km": travel_km,
        },
        actor=actor, at=at, status="offered",
    )


@atomic("respond_assignment")
def respond_assignment(
    repo: Repository, assignment_id: int, *, accept: bool, actor: str, at: str,
    on: str, reason: str = "", ) -> Row:
    parse_date(on, field="on")
    assignment = repo.get("official-assignment", assignment_id)
    if assignment["status"] != "offered":
        raise RefusalError("assignment_not_offered",
                           f"assignment is {assignment['status']}")
    if accept:
        repo.update("official-assignment", assignment_id, {"confirmed_on": on}, actor=actor, at=at)
        return repo.domain_transition("official-assignment", assignment_id, "confirmed",
            actor, at)
    require_reason(reason)
    repo.update("official-assignment", assignment_id, {"decline_reason": reason},
                actor=actor, at=at)
    return repo.domain_transition("official-assignment", assignment_id, "declined",
        actor, at, reason=reason)


@atomic("complete_assignment")
def complete_assignment(
    repo: Repository, assignment_id: int, *, actor: str, at: str, no_show: bool = False
) -> dict[str, object]:
    assignment = repo.get("official-assignment", assignment_id)
    if assignment["status"] not in ("offered", "confirmed"):
        raise RefusalError("assignment_not_completable",
                           f"assignment is {assignment['status']}")
    target = "no-show" if no_show else "completed"
    updated = repo.domain_transition("official-assignment", assignment_id, target, actor, at)
    fee = 0
    travel = 0
    if not no_show:
        fee = int(assignment["fee_cents"] or 0)
        travel = int(assignment["travel_km"] or 0) * TRAVEL_CENTS_PER_KM
        count = repo.store.scalar_int(
            "SELECT COUNT(*) FROM official_assignments"
            " WHERE official_id = ? AND status = 'completed'",
            (int(assignment["official_id"]),),
        )
        repo.set_derived("official", int(assignment["official_id"]),
                         {"fixtures_officiated": count}, at=at)
    return {"assignment": updated, "fee_cents": fee, "travel_cents": travel,
            "total_cents": fee + travel}


def unassigned_fixtures(repo: Repository, *, division_id: int, as_of: str) -> list[Row]:
    """Scheduled fixtures from as_of with no confirmed referee."""
    parse_date(as_of, field="as_of")
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at,"
        " h.name AS home_team, a.name AS away_team FROM fixtures f" + FIXTURE_TEAMS_JOIN +
        " WHERE f.division_id = ? AND f.status IN ('scheduled','confirmed')"
        " AND f.scheduled_on >= ? AND NOT EXISTS ("
        "   SELECT 1 FROM official_assignments oa WHERE oa.fixture_id = f.id"
        "   AND oa.assignment_role = 'referee' AND oa.status IN ('offered','confirmed'))"
        " ORDER BY f.scheduled_on, f.kickoff_at, f.id",
        (division_id, as_of),
    )


def official_statement(
    repo: Repository, official_id: int, *, season_id: int) -> dict[str, object]:
    """Completed-assignment fees and travel owed for one season.

    Travel is derived from kilometres at the standing rate, never typed;
    no-show and declined assignments earn nothing and are counted apart.
    """
    official = repo.get("official", official_id)
    rows = repo.store.query("SELECT a.assignment_role, a.status, COUNT(*) AS assignments,"
        " COALESCE(SUM(a.fee_cents), 0) AS fees_cents,"
        " COALESCE(SUM(a.travel_km), 0) AS travel_km"
        " FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id" + FIXTURE_DIVISION_JOIN +
        " WHERE a.official_id = ? AND d.season_id = ?"
        " GROUP BY a.assignment_role, a.status"
        " ORDER BY a.assignment_role, a.status",
        (official_id, season_id),
    )
    completed = [row for row in rows if row["status"] == "completed"]
    fees = sum(int(row["fees_cents"]) for row in completed)
    travel_km = sum(int(row["travel_km"]) for row in completed)
    return { "official_id": official_id,
        "official": official["full_name"],
        "season_id": season_id,
        "completed": sum(int(row["assignments"]) for row in completed),
        "fees_cents": fees,
        "travel_km": travel_km,
        "travel_cents": travel_km * TRAVEL_CENTS_PER_KM,
        "total_cents": fees + travel_km * TRAVEL_CENTS_PER_KM,
        "by_role": [
            { "role": row["assignment_role"],
                "status": row["status"],
                "assignments": row["assignments"],
                "fees_cents": row["fees_cents"] if row["status"] == "completed" else 0,}
            for row in rows
        ],}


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
    fixture, division = repo.fixture_and_division(fixture_id)
    if fixture["status"] in ("played", "forfeited", "cancelled", "abandoned"):
        raise RefusalError("fixture_not_assignable",
                           f"fixture is {fixture['status']}")
    panel = repo.list_rows("official", status="active", order_by="full_name")
    day_rows = repo.store.query(
        "SELECT a.official_id, a.fixture_id, f.kickoff_at, d.match_minutes,"
        " d.turnaround_minutes FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id" + FIXTURE_DIVISION_JOIN +
        " WHERE f.scheduled_on = ?"
        " AND a.status IN ('offered','confirmed','completed') AND f.id != ?",
        (fixture["scheduled_on"], fixture_id))
    here = repo.store.query(
        "SELECT official_id, assignment_role FROM official_assignments"
        " WHERE fixture_id = ?"
        " AND status IN ('offered','confirmed','completed')", (fixture_id,))
    filled = {str(row["assignment_role"]) for row in here}
    assigned_here = {int(row["official_id"]) for row in here}
    start, end = occupancy_window(str(fixture["kickoff_at"]),
                                  int(division["match_minutes"]),
                                  int(division["turnaround_minutes"]))
    held: dict[int, int] = {}
    clashing: set[int] = set()
    for row in day_rows:
        official_id = int(row["official_id"])
        held[official_id] = held.get(official_id, 0) + 1
        other_start, other_end = occupancy_window(
            str(row["kickoff_at"]), int(row["match_minutes"]),
            int(row["turnaround_minutes"]))
        if overlaps(start, end, other_start, other_end):
            clashing.add(official_id)
    roles: dict[str, object] = {}
    for role in CREW_ROLES:
        needed = required_official_level(int(division["tier"]), role)
        candidates: list[dict[str, object]] = []
        for official in panel:
            official_id = int(official["id"])
            facts = OfficialFacts(
                official_id=official_id, status=str(official["status"]),
                qualification_level=int(official["qualification_level"]),
                affiliated_team_id=official.get("affiliated_team_id"),
                assignments_that_day=held.get(official_id, 0))
            blockers = official_blockers(
                facts, division_tier=int(division["tier"]),
                assignment_role=role,
                home_team_id=int(fixture["home_team_id"]),
                away_team_id=int(fixture["away_team_id"]),
                max_matches_per_day=max_matches_per_day)
            if blockers or official_id in clashing or official_id in assigned_here:
                continue
            candidates.append({
                "official_id": official_id, "name": official["full_name"],
                "level": facts.qualification_level,
                "held_that_day": facts.assignments_that_day})
        candidates.sort(key=lambda row: (int(row["held_that_day"]),
                                         int(row["level"]),
                                         str(row["name"])))
        roles[role] = {"required_level": needed,
                       "filled": role in filled,
                       "candidates": candidates[:limit]}
    return {"fixture_id": fixture_id, "scheduled_on": fixture["scheduled_on"],
            "kickoff_at": fixture["kickoff_at"], "roles": roles}
