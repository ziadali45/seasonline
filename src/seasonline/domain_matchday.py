"""Matchday readiness: can this fixture actually be played?

Confirmation is gated on every blocker being clear: a venue, a confirmed
referee, both squads at or above the division roster minimum, and no
approved player under an active suspension on the fixture date.  Readiness
is computed live at an explicit date and returned as data, so operators see
the full list rather than fixing one refusal at a time.
"""

from __future__ import annotations

from datetime import datetime, time

from seasonline.errors import RefusalError, require_status
from seasonline.matchday_planning import ReadinessFacts, readiness_checklist
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date, parse_time


def fixture_readiness(
    repo: Repository, fixture_id: int, *, as_of: str
) -> dict[str, object]:
    assessed_on = parse_date(as_of, field="as_of")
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
        )}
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
    team_ids = f"[{fixture['home_team_id']}, {fixture['away_team_id']}]"
    season_id = int(division["season_id"])
    scheduled_on = str(fixture["scheduled_on"])
    missing_clearances = repo.store.scalar_int(
        "SELECT COUNT(*) FROM registrations r"
        " WHERE r.season_id = ? AND r.status = 'approved'"
        " AND r.team_id IN (SELECT value FROM json_each(?))"
        " AND NOT EXISTS (SELECT 1 FROM medical_clearances c"
        "   WHERE c.player_id = r.player_id AND c.status = 'valid'"
        "   AND c.cleared_on <= ? AND c.expires_on >= ?)",
        (season_id, team_ids, scheduled_on, scheduled_on))
    kit_teams = repo.store.scalar_int(
        "SELECT COUNT(DISTINCT team_id) FROM kit_items"
        " WHERE status = 'issued' AND quantity > 0"
        " AND team_id IN (SELECT value FROM json_each(?))", (team_ids,))
    communications_sent = repo.store.scalar_int(
        "SELECT COUNT(*) FROM communications WHERE status = 'sent'"
        " AND sent_on IS NOT NULL AND sent_on <= ?"
        " AND (audience = 'all-teams' OR division_id = ?"
        "      OR team_id IN (SELECT value FROM json_each(?)))",
        (scheduled_on, int(fixture["division_id"]), team_ids))
    facts = ReadinessFacts(
        venue_confirmed=fixture["venue_id"] is not None,
        officials_confirmed=referee is not None,
        squads_registered=all(
            counts.get(team_id, 0) >= minimum
            for team_id in (int(fixture["home_team_id"]),
                            int(fixture["away_team_id"]))),
        clearances_valid=missing_clearances == 0 and not suspended,
        kit_issued=kit_teams == 2,
        communications_sent=communications_sent > 0)
    kickoff = datetime.combine(parse_date(scheduled_on, field="scheduled_on"),
                               parse_time(str(fixture["kickoff_at"])))
    assessed = datetime.combine(assessed_on, time.min)
    if assessed > kickoff:
        # The engine scores an assessment made before kickoff; after it
        # there is no honest score, so the fields say so instead.
        score: dict[str, object] = {
            "score": None, "verdict": None, "completed_checks": [],
            "scored_blockers": [], "minutes_to_kickoff": None,
            "assessment_note": "as_of is after kickoff; not scored"}
    else:
        report = readiness_checklist(facts, kickoff, assessed)
        score = {
            "score": report.score, "verdict": report.verdict,
            "completed_checks": list(report.completed),
            "scored_blockers": [
                {"name": name, "severity": severity, "weight": weight}
                for name, severity, weight in report.blockers],
            "minutes_to_kickoff": report.minutes_to_kickoff,
            "assessment_note": "hard blockers gate confirmation; the "
                               "score also weighs clearances, kit and "
                               "communications"}
    return {"fixture_id": fixture_id, "scheduled_on": scheduled_on,
            "ready": not blockers, "blockers": blockers, **score}


@atomic("confirm_fixture")
def confirm_fixture(repo: Repository, fixture_id: int, *, as_of: str, actor: str, at: str) -> Row:
    """Confirm only when readiness is clear; blockers refuse together."""
    fixture = repo.get("fixture", fixture_id)
    require_status(fixture, ("scheduled",), "fixture_not_scheduled",
                   "fixture")
    readiness = fixture_readiness(repo, fixture_id, as_of=as_of)
    blockers = readiness["blockers"]
    if isinstance(blockers, list) and blockers:
        raise RefusalError( "fixture_not_ready",
            "; ".join(str(blocker) for blocker in blockers),
        )
    return repo.domain_transition(
        "fixture", fixture_id, "confirmed", actor, at
    )
