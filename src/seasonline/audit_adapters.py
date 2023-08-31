"""Live audit adapters: pure audit engines over stored rows.

These reports exist to catch drift the write paths should have
prevented -- a roster approved before an age band tightened, a shirt
clash introduced by import -- so they read approved rows as stored
and report breaches as data.  Nothing here repairs; reconciliation
and the domain verbs own writes.
"""

from __future__ import annotations

from seasonline.eligibility_rules import (
    AgeBand,
    RosterPlayer,
    RosterRules,
    audit_roster,
    check_age_band,
)
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def team_roster_audit(repo: Repository, team_id: int, *,
                      min_goalkeepers: int = 1,
                      playing_up_years: int = 0) -> dict[str, object]:
    """Audit one team's approved roster for its division's season.

    Size limits come from the division (``roster_min``/``roster_max``);
    a division allowing more than sixty exceeds the published audit
    rules and refuses in the engine rather than being silently capped.
    Shirt numbers prefer the registration's, falling back to the
    player's, then zero -- which the audit flags out of range instead
    of inventing a number.  Age verdicts need both division bounds;
    with either missing the squad is reported ``unbanded`` and no age
    judgement is made.  ``ok`` requires a clean composition audit and,
    when banded, every player age-eligible at season start.
    """
    team = repo.get("team", team_id)
    division = repo.get("division", int(team["division_id"]))
    season = repo.get("season", int(division["season_id"]))
    rows = repo.store.query(
        "SELECT p.id AS player_id, p.full_name, p.date_of_birth,"
        " p.position, COALESCE(r.shirt_number, p.shirt_number, 0)"
        "   AS shirt_number"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " WHERE r.team_id = ? AND r.season_id = ?"
        " AND r.status = 'approved' ORDER BY p.full_name, p.id",
        (team_id, int(season["id"])))
    min_age, max_age = division["min_age"], division["max_age"]
    band = None
    if min_age is not None and max_age is not None:
        band = AgeBand(int(min_age), int(max_age))
    season_start = parse_date(str(season["starts_on"]), field="starts_on")
    players: list[dict[str, object]] = []
    roster: list[RosterPlayer] = []
    age_issues: list[str] = []
    for row in rows:
        verdict = None
        category = "unbanded"
        if band is not None:
            verdict = check_age_band(
                parse_date(str(row["date_of_birth"]),
                           field="date_of_birth"),
                band, season_start, playing_up_years)
            category = verdict.category
            if not verdict.eligible:
                age_issues.append(
                    f"age_ineligible:{row['player_id']}:{category}")
        roster.append(RosterPlayer(
            player_id=str(row["player_id"]),
            position=str(row["position"] or ""),
            shirt_number=int(row["shirt_number"]), age_group=category))
        players.append({
            "player_id": int(row["player_id"]),
            "player": row["full_name"], "position": row["position"],
            "shirt_number": int(row["shirt_number"]),
            "age_at_season_start": None if verdict is None
            else verdict.age_at_start,
            "age_category": category,
            "age_eligible": None if verdict is None else verdict.eligible})
    audit = audit_roster(tuple(roster), RosterRules(
        min_size=int(division["roster_min"]),
        max_size=int(division["roster_max"]),
        min_goalkeepers=min_goalkeepers, shirt_min=1, shirt_max=99))
    issues = [*audit.issues, *age_issues]
    return {"team_id": team_id, "team": team["name"],
            "division_id": int(division["id"]),
            "season_id": int(season["id"]),
            "age_band": None if band is None else {
                "min_age": band.min_age, "max_age": band.max_age},
            "size": audit.size, "goalkeepers": audit.goalkeepers,
            "ok": not issues, "issues": issues,
            "group_counts": [list(pair) for pair in audit.group_counts],
            "players": players}
