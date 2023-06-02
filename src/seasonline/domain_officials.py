"""Official assignments: conflicts, affiliation, qualification, fees.

An official cannot cover two overlapping fixtures, cannot officiate a team
they are affiliated with, and a referee below the division tier requirement
(level >= 6 - tier, floored at 1) is refused rather than quietly accepted.
Assignment fees accrue on completion, with travel paid per kilometre.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import minutes_of, overlaps, parse_date, parse_time

TRAVEL_CENTS_PER_KM = 45


def required_level(division_tier: int) -> int:
    return max(1, 6 - division_tier)


def assignment_conflicts(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str
) -> list[str]:
    fixture = repo.get("fixture", fixture_id)
    official = repo.get("official", official_id)
    division = repo.get("division", int(fixture["division_id"]))
    conflicts: list[str] = []
    if official["status"] not in ("active",):
        conflicts.append(f"official is {official['status']}")
    if fixture["status"] in ("played", "forfeited", "cancelled", "abandoned"):
        conflicts.append(f"fixture is {fixture['status']}")
    affiliated = official.get("affiliated_team_id")
    if affiliated in (fixture["home_team_id"], fixture["away_team_id"]):
        conflicts.append("official is affiliated with a playing team")
    if assignment_role == "referee":
        needed = required_level(int(division["tier"]))
        if int(official["qualification_level"]) < needed:
            conflicts.append(
                f"referee level {official['qualification_level']} below required {needed}"
            )
    taken = repo.store.query_one(
        "SELECT id FROM official_assignments WHERE fixture_id = ?"
        " AND assignment_role = ? AND status IN ('offered','confirmed','completed')",
        (fixture_id, assignment_role),
    )
    if taken is not None:
        conflicts.append(f"{assignment_role} already assigned on this fixture")
    start = minutes_of(parse_time(str(fixture["kickoff_at"])))
    end = start + int(division["match_minutes"]) + int(division["turnaround_minutes"])
    same_day = repo.store.query(
        "SELECT a.fixture_id, f.kickoff_at, d.match_minutes, d.turnaround_minutes"
        " FROM official_assignments a JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE a.official_id = ? AND f.scheduled_on = ?"
        " AND a.status IN ('offered','confirmed','completed') AND f.id != ?",
        (official_id, fixture["scheduled_on"], fixture_id),
    )
    for other in same_day:
        other_start = minutes_of(parse_time(str(other["kickoff_at"])))
        other_end = other_start + int(other["match_minutes"]) + int(other["turnaround_minutes"])
        if overlaps(start, end, other_start, other_end):
            conflicts.append(f"official already covers fixture {other['fixture_id']} then")
    return conflicts


def assign_official(
    repo: Repository, *, fixture_id: int, official_id: int, assignment_role: str,
    actor: str, at: str, fee_cents: int = 0, travel_km: int = 0,
) -> Row:
    if fee_cents < 0 or travel_km < 0:
        raise InputError("assignment_negative", "fee and travel must not be negative")
    with repo.store.transaction():
        conflicts = assignment_conflicts(
            repo, fixture_id=fixture_id, official_id=official_id,
            assignment_role=assignment_role,
        )
        if conflicts:
            raise RefusalError("assignment_conflict", "; ".join(conflicts))
        return repo.create(
            "official-assignment",
            {
                "fixture_id": fixture_id, "official_id": official_id,
                "assignment_role": assignment_role, "fee_cents": fee_cents,
                "travel_km": travel_km,
            },
            actor=actor, at=at, status="offered",
        )


def respond_assignment(
    repo: Repository, assignment_id: int, *, accept: bool, actor: str, at: str,
    on: str, reason: str = "",
) -> Row:
    parse_date(on, field="on")
    with repo.store.transaction():
        assignment = repo.get("official-assignment", assignment_id)
        if assignment["status"] != "offered":
            raise RefusalError("assignment_not_offered",
                               f"assignment is {assignment['status']}")
        if accept:
            repo.update("official-assignment", assignment_id, {"confirmed_on": on},
                        actor=actor, at=at)
            return repo.domain_transition("official-assignment", assignment_id, "confirmed",
                actor, at)
        require_reason(reason)
        repo.update("official-assignment", assignment_id, {"decline_reason": reason},
                    actor=actor, at=at)
        return repo.domain_transition("official-assignment", assignment_id, "declined",
            actor, at, reason=reason)


def complete_assignment(
    repo: Repository, assignment_id: int, *, actor: str, at: str, no_show: bool = False
) -> dict[str, object]:
    with repo.store.transaction():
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
    return repo.store.query(
        "SELECT f.id AS fixture_id, f.scheduled_on, f.kickoff_at,"
        " h.name AS home_team, a.name AS away_team FROM fixtures f"
        " JOIN teams h ON h.id = f.home_team_id JOIN teams a ON a.id = f.away_team_id"
        " WHERE f.division_id = ? AND f.status IN ('scheduled','confirmed')"
        " AND f.scheduled_on >= ? AND NOT EXISTS ("
        "   SELECT 1 FROM official_assignments oa WHERE oa.fixture_id = f.id"
        "   AND oa.assignment_role = 'referee' AND oa.status IN ('offered','confirmed'))"
        " ORDER BY f.scheduled_on, f.kickoff_at, f.id",
        (division_id, as_of),
    )


def official_statement(
    repo: Repository, official_id: int, *, season_id: int
) -> dict[str, object]:
    """Completed-assignment fees and travel owed for one season.

    Travel is derived from kilometres at the standing rate, never typed;
    no-show and declined assignments earn nothing and are counted apart.
    """
    official = repo.get("official", official_id)
    rows = repo.store.query(
        "SELECT a.assignment_role, a.status, COUNT(*) AS assignments,"
        " COALESCE(SUM(a.fee_cents), 0) AS fees_cents,"
        " COALESCE(SUM(a.travel_km), 0) AS travel_km"
        " FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE a.official_id = ? AND d.season_id = ?"
        " GROUP BY a.assignment_role, a.status"
        " ORDER BY a.assignment_role, a.status",
        (official_id, season_id),
    )
    completed = [row for row in rows if row["status"] == "completed"]
    fees = sum(int(row["fees_cents"]) for row in completed)
    travel_km = sum(int(row["travel_km"]) for row in completed)
    return {
        "official_id": official_id,
        "official": official["full_name"],
        "season_id": season_id,
        "completed": sum(int(row["assignments"]) for row in completed),
        "fees_cents": fees,
        "travel_km": travel_km,
        "travel_cents": travel_km * TRAVEL_CENTS_PER_KM,
        "total_cents": fees + travel_km * TRAVEL_CENTS_PER_KM,
        "by_role": [
            {
                "role": row["assignment_role"],
                "status": row["status"],
                "assignments": row["assignments"],
                "fees_cents": row["fees_cents"] if row["status"] == "completed" else 0,
            }
            for row in rows
        ],
    }
