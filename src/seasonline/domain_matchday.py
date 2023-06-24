"""Matchday readiness: can this fixture actually be played?

Confirmation is gated on every blocker being clear: a venue, a confirmed
referee, both squads at or above the division roster minimum, and no
approved player under an active suspension on the fixture date.  Readiness
is computed live at an explicit date and returned as data, so operators see
the full list rather than fixing one refusal at a time.
"""

from __future__ import annotations

from seasonline.errors import RefusalError, require_status
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


def fixture_readiness(
    repo: Repository, fixture_id: int, *, as_of: str
) -> dict[str, object]:
    parse_date(as_of, field="as_of")
    fixture = repo.get("fixture", fixture_id)
    division = repo.get("division", int(fixture["division_id"]))
    blockers: list[str] = []
    if fixture["status"] not in ("scheduled", "confirmed"):
        blockers.append(f"fixture is {fixture['status']}")
    if fixture["venue_id"] is None:
        blockers.append("no venue assigned")
    referee = repo.store.query_one(
        "SELECT id FROM official_assignments WHERE fixture_id = ?"
        " AND assignment_role = 'referee' AND status = 'confirmed'",
        (fixture_id,),
    )
    if referee is None:
        blockers.append("no confirmed referee")
    teams = repo.get_many(
        "team", [int(fixture["home_team_id"]), int(fixture["away_team_id"])]
    )
    counts = {
        int(row["team_id"]): int(row["approved"])
        for row in repo.store.query(
            "SELECT team_id, COUNT(*) AS approved FROM registrations"
            " WHERE season_id = ? AND status = 'approved'"
            " AND team_id IN (SELECT value FROM json_each(?))"
            " GROUP BY team_id",
            (int(division["season_id"]),
             f"[{fixture['home_team_id']}, {fixture['away_team_id']}]"),
        )
    }
    minimum = int(division["roster_min"])
    for team_id in (int(fixture["home_team_id"]), int(fixture["away_team_id"])):
        approved = counts.get(team_id, 0)
        if approved < minimum:
            name = teams[team_id]["name"] if team_id in teams else team_id
            blockers.append(
                f"{name} has {approved} approved players,"
                f" division minimum is {minimum}"
            )
    suspended = repo.store.query(
        "SELECT p.full_name FROM suspensions s"
        " JOIN registrations r ON r.player_id = s.player_id"
        "   AND r.status = 'approved' AND r.season_id = ?"
        " JOIN players p ON p.id = s.player_id"
        " WHERE s.status = 'active' AND s.starts_on <= ?"
        " AND (s.ends_on IS NULL OR s.ends_on >= ?)"
        " AND r.team_id IN (SELECT value FROM json_each(?))"
        " ORDER BY p.full_name",
        (int(division["season_id"]), fixture["scheduled_on"],
         fixture["scheduled_on"],
         f"[{fixture['home_team_id']}, {fixture['away_team_id']}]"),
    )
    for row in suspended:
        blockers.append(
            f"{row['full_name']} is suspended on {fixture['scheduled_on']}"
        )
    return {
        "fixture_id": fixture_id,
        "scheduled_on": fixture["scheduled_on"],
        "ready": not blockers,
        "blockers": blockers,
    }


def confirm_fixture(
    repo: Repository, fixture_id: int, *, as_of: str, actor: str, at: str
) -> Row:
    """Confirm only when readiness is clear; blockers refuse together."""
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        require_status(fixture, ("scheduled",), "fixture_not_scheduled",
                       "fixture")
        readiness = fixture_readiness(repo, fixture_id, as_of=as_of)
        blockers = readiness["blockers"]
        if isinstance(blockers, list) and blockers:
            raise RefusalError(
                "fixture_not_ready",
                "; ".join(str(blocker) for blocker in blockers),
            )
        return repo.domain_transition(
            "fixture", fixture_id, "confirmed", actor, at
        )
