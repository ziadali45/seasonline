"""Official assignments: conflicts, affiliation, qualification, fees.

An official cannot cover two overlapping fixtures, cannot officiate a team
they are affiliated with, and a referee below the division tier requirement
(level >= 6 - tier, floored at 1) is refused rather than quietly accepted.
Assignment fees accrue on completion, with travel paid per kilometre.
"""

from __future__ import annotations

from seasonline.errors import (
    InputError,
    RefusalError,
    require_reason,
    require_status,
)
from seasonline.fixture_constraints import (
    official_blockers,
    required_official_level,
)
from seasonline.officials_crew_plan import _day_load, _official_facts, officials_plan
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    FIXTURE_TEAMS_JOIN,
    assignment_fixture_join,
    upcoming_fixture_clause,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

TRAVEL_CENTS_PER_KM = 45

__all__ = ["officials_plan"]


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
    _fixture, official_division = repo.fixture_and_division(fixture_id)
    return {"fixture_id": fixture_id, "official_id": official_id,
            "assignment_role": assignment_role,
            "required_level": required_official_level(
                int(official_division["tier"]), assignment_role),
            "eligible": not conflicts, "conflicts": conflicts}


def assignment_conflicts(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str,
    max_matches_per_day: int = 2) -> list[str]:
    """Grade, affiliation, daily-cap, role-taken and overlap assignment_blockers."""
    assignment_fixture, assignment_division = repo.fixture_and_division(fixture_id)
    official = repo.get("official", official_id)
    assignment_blockers: list[str] = []
    if assignment_fixture["status"] in ("played", "forfeited", "cancelled", "abandoned"):
        assignment_blockers.append(f"fixture is {assignment_fixture['status']}")
    held, overlapping = _day_load(repo, assignment_fixture, assignment_division, official_id)
    facts = _official_facts(official, held)
    for blocker in official_blockers(
            facts, division_tier=int(assignment_division["tier"]),
            assignment_role=assignment_role,
            home_team_id=int(assignment_fixture["home_team_id"]),
            away_team_id=int(assignment_fixture["away_team_id"]),
            max_matches_per_day=max_matches_per_day):
        assignment_blockers.append(_blocker_message(blocker, assignment_role))
    taken = repo.store.query_one(
        "SELECT id FROM official_assignments WHERE fixture_id = ?"
        " AND assignment_role = ? AND status IN ('offered','confirmed','completed')",
        (fixture_id, assignment_role),
    )
    if taken is not None:
        assignment_blockers.append(f"{assignment_role} already assigned on this fixture")
    for other_id in overlapping.get(official_id, []):
        assignment_blockers.append(f"official already covers fixture {other_id} then")
    return assignment_blockers


@atomic("assign_official")
def assign_official(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str,
    actor: str, at: str, fee_cents: int = 0, travel_km: int = 0,
    max_matches_per_day: int = 2, ) -> Row:
    if fee_cents < 0 or travel_km < 0:
        raise InputError("assignment_negative", "fee and travel must not be negative")
    official_conflicts = assignment_conflicts(
        repo, fixture_id=fixture_id, official_id=official_id,
        assignment_role=assignment_role,
        max_matches_per_day=max_matches_per_day,
    )
    if official_conflicts:
        raise RefusalError("assignment_conflict", "; ".join(official_conflicts))
    return repo.create("official-assignment",
        { "fixture_id": fixture_id, "official_id": official_id,
            "assignment_role": assignment_role, "fee_cents": fee_cents,
            "travel_km": travel_km,},
        actor=actor, at=at, status="offered",
    )


@atomic("respond_assignment")
def respond_assignment(
    repo: Repository, assignment_id: int, *, accept: bool, actor: str, at: str,
    on: str, reason: str = "", ) -> Row:
    responded_on = parse_date(on, field="on").isoformat()
    assignment = repo.get("official-assignment", assignment_id)
    require_status(assignment, ("offered",), "assignment_not_offered", "assignment")
    if accept:
        repo.update("official-assignment", assignment_id,
                    {"confirmed_on": responded_on}, actor=actor, at=at)
        return repo.domain_transition("official-assignment", assignment_id, "confirmed",
            actor, at)
    require_reason(reason)
    repo.update("official-assignment", assignment_id,
                {"decline_reason": reason}, actor=actor, at=at)
    return repo.domain_transition(
        "official-assignment", assignment_id, "declined", actor, at, reason=reason)


@atomic("complete_assignment")
def complete_assignment(
    repo: Repository, assignment_id: int, *, actor: str, at: str, no_show: bool = False
) -> dict[str, object]:
    assignment = repo.get("official-assignment", assignment_id)
    require_status(assignment, ("offered", "confirmed"),
                   "assignment_not_completable", "assignment")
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
    unassigned_from = parse_date(as_of, field="as_of").isoformat()
    return repo.store.query("SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at,"
        " h.name AS home_team, a.name AS away_team FROM fixtures f" + FIXTURE_TEAMS_JOIN +
        " WHERE f.division_id = ? AND " + upcoming_fixture_clause() +
        " AND f.scheduled_on >= ? AND NOT EXISTS ("
        "   SELECT 1 FROM official_assignments oa WHERE oa.fixture_id = f.id"
        "   AND oa.assignment_role = 'referee' AND oa.status IN ('offered','confirmed'))"
        " ORDER BY f.scheduled_on, f.kickoff_at, f.id",
        (division_id, unassigned_from),
    )


def official_statement( repo: Repository, official_id: int, *, season_id: int) -> dict[str, object]:
    """Completed-assignment fees and travel owed for one season.

    Travel is derived from kilometres at the standing rate, never typed;
    no-show and declined assignments earn nothing and are counted apart.
    """
    official = repo.get("official", official_id)
    statement_rows = repo.store.query("SELECT a.assignment_role, a.status, COUNT(*) AS assignments,"
        " COALESCE(SUM(a.fee_cents), 0) AS fees_cents,"
        " COALESCE(SUM(a.travel_km), 0) AS travel_km"
        + assignment_fixture_join("a.official_id = ? AND d.season_id = ?") +
        " GROUP BY a.assignment_role, a.status"
        " ORDER BY a.assignment_role, a.status",
        (official_id, season_id),
    )
    completed = [row for row in statement_rows if row["status"] == "completed"]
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
            for row in statement_rows
        ],}


