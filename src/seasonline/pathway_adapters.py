"""Live adapters for homegrown credits and reserve call-ups.

Training years read from registration history: a season approved
with a side of the same club counts a club year, any approved
season counts an association year.  Reserve call-ups count senior
event appearances for other sides of the club in non-youth
divisions.  Facts are derived from stored rows and named as
such; nothing here writes.
"""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.pathway_credits import CreditEntry, homegrown_credit_board
from seasonline.repository import Repository
from seasonline.reserve_pathway import CallUpEntry, reserve_callup_board
from seasonline.sql_shapes import (
    FIXTURE_DIVISION_JOIN,
    REGISTRATION_PLAYER_NAME_JOIN,
    REGISTRATION_TEAM_JOIN,
    TEAM_DIVISION_JOIN,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

PathwayBoard = dict[str, object]


def _club_key(team: dict[str, object]) -> str:
    """Club identity of a team row: club name, else the team name."""
    return str(team["club_name"] or team["name"])


def _approved_squad(repo: Repository, team_id: int,
                    season_id: int) -> list[Row]:
    """Approved squad rows (player id and name) in name order."""
    return repo.store.query(
        "SELECT r.player_id, p.full_name FROM registrations r"
        + REGISTRATION_PLAYER_NAME_JOIN
        + " WHERE r.team_id = ? AND r.season_id = ?"
        " AND r.status = 'approved' ORDER BY p.full_name, r.player_id",
        (team_id, season_id))


def _checked_squad(repo: Repository, team_id: int, season_id: int,
                   as_of: str, empty_code: str) -> list[Row]:
    """Season and date validated, squad present or typed refusal."""
    repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    squad = _approved_squad(repo, team_id, season_id)
    if not squad:
        raise RefusalError(empty_code,
                           "team has no approved squad this season")
    return squad


def team_homegrown_credits(repo: Repository, team_id: int, *,
                           season_id: int, as_of: str,
                           required_years: int = 3,
                           quota_minimum: int = 8) -> PathwayBoard:
    """Homegrown credit board for a team's approved squad."""
    credit_team = repo.get("team", team_id)
    squad_rows = _checked_squad(repo, team_id, season_id, as_of,
                                "homegrown_no_squad")
    history_rows = repo.store.query(
        "SELECT r.player_id, r.season_id, t.club_name, t.name AS team_name"
        " FROM registrations r JOIN teams t ON t.id = r.team_id"
        " WHERE r.status = 'approved' AND r.player_id IN ("
        " SELECT player_id FROM registrations WHERE team_id = ?"
        " AND season_id = ? AND status = 'approved')",
        (team_id, season_id))
    club_name = _club_key(credit_team)
    club_years: dict[int, set[int]] = {}
    association_years: dict[int, set[int]] = {}
    for history in history_rows:
        player_id = int(history["player_id"])
        association_years.setdefault(player_id, set()).add(
            int(history["season_id"]))
        if str(history["club_name"] or history["team_name"]) == club_name:
            club_years.setdefault(player_id, set()).add(
                int(history["season_id"]))
    board = homegrown_credit_board([CreditEntry(
        credit_player_id=int(row["player_id"]),
        credit_name=str(row["full_name"]),
        credit_club_years=len(club_years.get(int(row["player_id"]), set())),
        credit_association_years=len(
            association_years.get(int(row["player_id"]), set())))
        for row in squad_rows],
        required_years=required_years, quota_minimum=quota_minimum)
    return {"team_id": team_id, "team": credit_team["name"],
            "club": club_name, "season_id": season_id, "as_of": as_of,
            "required_years": required_years,
            "quota_minimum": quota_minimum,
            "club_trained": board.credit_club_trained,
            "association_trained": board.credit_association_trained,
            "not_homegrown": board.credit_not_homegrown,
            "total_credit_basis_points": board.credit_total_bp,
            "shortfall": board.credit_shortfall,
            "verdict": board.credit_verdict,
            "players": [{"player_id": line.credit_line_player_id,
                         "player": line.credit_line_name,
                         "status": line.credit_line_status,
                         "credit_basis_points": line.credit_line_credit_bp,
                         "years_short": line.credit_line_years_short}
                        for line in board.credit_lines]}


def team_reserve_callup(repo: Repository, team_id: int, *,
                        season_id: int, as_of: str,
                        senior_cap: int = 5) -> PathwayBoard:
    """Reserve call-up board for a team's approved squad."""
    reserve_team = repo.get("team", team_id)
    squad_rows = _checked_squad(repo, team_id, season_id, as_of,
                                "callup_no_squad")
    club_name = _club_key(reserve_team)
    appearance_rows = repo.store.query(
        "SELECT e.player_id, e.team_id, d.max_age,"
        " COUNT(DISTINCT e.fixture_id) AS appearances"
        " FROM match_events e JOIN fixtures f ON f.id = e.fixture_id"
        + FIXTURE_DIVISION_JOIN
        + " JOIN teams t ON t.id = e.team_id"
        " WHERE d.season_id = ? AND e.status != 'void'"
        " AND COALESCE(t.club_name, t.name) = ?"
        " GROUP BY e.player_id, e.team_id, d.max_age",
        (season_id, club_name))
    senior_registered = {int(row["player_id"]) for row in repo.store.query(
        "SELECT r.player_id FROM registrations r"
        + REGISTRATION_TEAM_JOIN + TEAM_DIVISION_JOIN
        + " WHERE r.season_id = ? AND r.status = 'approved'"
        " AND r.team_id != ? AND COALESCE(t.club_name, t.name) = ?"
        " AND (d.max_age IS NULL OR d.max_age > 18)",
        (season_id, team_id, club_name))}
    reserve_apps: dict[int, int] = {}
    senior_apps: dict[int, int] = {}
    for appearance in appearance_rows:
        player_id = int(appearance["player_id"])
        if int(appearance["team_id"]) == team_id:
            reserve_apps[player_id] = reserve_apps.get(player_id, 0) + int(
                appearance["appearances"])
        elif appearance["max_age"] is None or int(
                appearance["max_age"]) > 18:
            senior_apps[player_id] = senior_apps.get(player_id, 0) + int(
                appearance["appearances"])
    board = reserve_callup_board([CallUpEntry(
        callup_player_id=int(row["player_id"]),
        callup_name=str(row["full_name"]),
        callup_reserve_appearances=reserve_apps.get(
            int(row["player_id"]), 0),
        callup_senior_appearances=senior_apps.get(
            int(row["player_id"]), 0),
        callup_senior_registered=int(row["player_id"]) in senior_registered)
        for row in squad_rows], senior_cap=senior_cap)
    return {"team_id": team_id, "team": reserve_team["name"],
            "season_id": season_id, "as_of": as_of,
            "senior_cap": senior_cap,
            "within_cap": board.callup_within_cap,
            "at_cap": board.callup_at_cap,
            "over_cap": board.callup_over_cap,
            "registered": board.callup_registered,
            "players": [{"player_id": line.callup_line_player_id,
                         "player": line.callup_line_name,
                         "senior_appearances":
                             line.callup_line_senior_appearances,
                         "remaining": line.callup_line_remaining,
                         "status": line.callup_line_status}
                        for line in board.callup_lines]}
