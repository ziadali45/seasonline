"""Live discipline views: suspension scope, sanctions, cards, appeals.

Computed from stored cases, suspensions, events and fixtures at
explicit dates.  The pure tariff/appeal engines own pricing and
deadline arithmetic; these adapters feed them stored history.
"""

from __future__ import annotations

from seasonline.repository import Repository
from seasonline.sql_shapes import SUSPENSION_CASE_JOINS, active_suspension_clause
from seasonline.timeutil import parse_date


def _player_team_fixtures(repo: Repository, player_id: int, *,
                          statuses: tuple[str, str], on: str,
                          upcoming: bool) -> list[dict[str, object]]:
    """Player's approved-team fixtures in two statuses around ``on``.

    Played/forfeited fixtures up to ``on`` measure serving;
    scheduled/confirmed after ``on`` name the next counting fixture.
    Status pairs are fixed call-site literals, bound as parameters.
    """
    comparison = ">" if upcoming else "<="
    return repo.store.query(
        "SELECT f.id AS fixture_id, f.scheduled_on, f.division_id, f.status"
        " FROM fixtures f JOIN registrations r"
        "   ON r.team_id IN (f.home_team_id, f.away_team_id)"
        " WHERE r.player_id = ? AND r.status = 'approved'"
        f" AND f.status IN (?, ?) AND f.scheduled_on {comparison} ?"
        " ORDER BY f.scheduled_on, f.id",
        (player_id, statuses[0], statuses[1], on))


def player_suspension_scope(repo: Repository, player_id: int, *,
                            on: str) -> dict[str, object]:
    """Active suspensions with competition scope and serving detail.

    A suspension from a case tied to a fixture serves only in that
    fixture's division; one with no case fixture serves everywhere.
    Served matches are the player's approved team's played/forfeited
    fixtures in scope on or after the suspension start and on or
    before ``on`` -- postponed or scheduled fixtures never decrement
    the counter.  ``remaining`` floors at zero with ``over_served``
    flagged when more counting fixtures were played than banned.
    """
    day = parse_date(on, field="on")
    player = repo.get("player", player_id)
    suspensions = repo.store.query(
        "SELECT s.id AS suspension_id, s.case_id, s.starts_on, s.ends_on,"
        " s.matches_banned, s.matches_served, s.reason,"
        " c.offence, cf.division_id AS scope_division_id,"
        " d.name AS scope_division"
        " FROM suspensions s" + SUSPENSION_CASE_JOINS
        + " LEFT JOIN divisions d ON d.id = cf.division_id"
        " WHERE s.player_id = ? AND " + active_suspension_clause("s")
        + " ORDER BY s.starts_on, s.id",
        (player_id, day.isoformat(), day.isoformat()))
    played_fixtures = _player_team_fixtures(
        repo, player_id, statuses=("played", "forfeited"),
        on=day.isoformat(), upcoming=False)
    upcoming_fixtures = _player_team_fixtures(
        repo, player_id, statuses=("scheduled", "confirmed"),
        on=day.isoformat(), upcoming=True)
    details: list[dict[str, object]] = []
    for suspension in suspensions:
        scope_id = suspension["scope_division_id"]
        served_fixtures = [
            fixture_row for fixture_row in played_fixtures
            if str(fixture_row["scheduled_on"]) >= str(suspension["starts_on"])
            and (scope_id is None
                 or int(fixture_row["division_id"]) == int(scope_id))]
        served = len(served_fixtures)
        banned = int(suspension["matches_banned"])
        next_fixture = next(
            (fixture_row for fixture_row in upcoming_fixtures
             if scope_id is None
             or int(fixture_row["division_id"]) == int(scope_id)), None)
        details.append({
            "suspension_id": suspension["suspension_id"],
            "case_id": suspension["case_id"], "offence": suspension["offence"],
            "reason": suspension["reason"],
            "starts_on": suspension["starts_on"],
            "ends_on": suspension["ends_on"],
            "scope": ("division" if scope_id is not None else "all_competitions"),
            "scope_division_id": scope_id,
            "scope_division": suspension["scope_division"],
            "matches_banned": banned, "matches_served": served,
            "stored_matches_served": suspension["matches_served"],
            "remaining": max(0, banned - served),
            "over_served": served > banned,
            "served_fixtures": served_fixtures,
            "next_counting_fixture": next_fixture})
    return {"player_id": player_id, "player": player["full_name"], "on": on,
            "banned": bool(details), "active_suspensions": details,
            "total_remaining": sum(int(item["remaining"]) for item in details)}
