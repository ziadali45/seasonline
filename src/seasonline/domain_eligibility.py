"""Registration and eligibility rules.

A player may hold one approved registration per season.  Registration is
refused outside the season window, outside the division age band (age on the
season start date), beyond the roster maximum, or while the player is
suspended on the registration date.  Every refusal is typed; eligibility
checks return the full reason list so a secretary sees all blockers at once.
"""

from __future__ import annotations

from datetime import date

from seasonline.errors import RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import age_on, parse_date

ACTIVE_REGISTRATION = ("pending", "approved")


def _division_for_team(repo: Repository, team: Row) -> Row:
    return repo.get("division", int(team["division_id"]))


def _season_for_division(repo: Repository, division: Row) -> Row:
    return repo.get("season", int(division["season_id"]))


def eligibility_reasons(
    repo: Repository, *, player_id: int, team_id: int, on: date
) -> list[str]:
    """All reasons a player cannot register for a team on ``on`` (empty = ok)."""
    player = repo.get("player", player_id)
    team = repo.get("team", team_id)
    division = _division_for_team(repo, team)
    season = _season_for_division(repo, division)
    reasons: list[str] = []
    if player["status"] in ("retired", "archived"):
        reasons.append(f"player is {player['status']}")
    if team["status"] in ("withdrawn", "archived", "suspended"):
        reasons.append(f"team is {team['status']}")
    opens = parse_date(str(season["registration_opens_on"]))
    closes = parse_date(str(season["registration_closes_on"]))
    if on < opens:
        reasons.append(f"registration opens {opens.isoformat()}")
    if on > closes:
        reasons.append(f"registration closed {closes.isoformat()}")
    age = age_on(parse_date(str(player["date_of_birth"])),
                 parse_date(str(season["starts_on"])))
    if division["min_age"] is not None and age < int(division["min_age"]):
        reasons.append(f"age {age} below division minimum {division['min_age']}")
    if division["max_age"] is not None and age > int(division["max_age"]):
        reasons.append(f"age {age} above division maximum {division['max_age']}")
    clash = repo.store.query_one(
        "SELECT r.id, t.name AS team_name FROM registrations r"
        " JOIN teams t ON t.id = r.team_id"
        " WHERE r.player_id = ? AND r.season_id = ? AND r.status IN ('pending','approved')"
        " AND r.team_id != ?",
        (player_id, int(season["id"]), team_id),
    )
    if clash is not None:
        reasons.append(f"already registered with {clash['team_name']} this season")
    roster = repo.store.scalar(
        "SELECT COUNT(*) FROM registrations WHERE team_id = ? AND season_id = ?"
        " AND status IN ('pending','approved')",
        (team_id, int(season["id"])),
    )
    if int(roster or 0) >= int(division["roster_max"]):
        reasons.append(f"roster full at {division['roster_max']}")
    banned = repo.store.query_one(
        "SELECT id FROM suspensions WHERE player_id = ? AND status = 'active'"
        " AND starts_on <= ? AND (ends_on IS NULL OR ends_on >= ?)",
        (player_id, on.isoformat(), on.isoformat()),
    )
    if banned is not None:
        reasons.append("player is suspended on that date")
    return reasons


def register_player(
    repo: Repository, *, player_id: int, team_id: int, registered_on: str,
    actor: str, at: str, shirt_number: int | None = None,
    consent_recorded: bool = False,
) -> Row:
    on = parse_date(registered_on, field="registered_on")
    reasons = eligibility_reasons(repo, player_id=player_id, team_id=team_id, on=on)
    if reasons:
        raise RefusalError("registration_ineligible", "; ".join(reasons))
    team = repo.get("team", team_id)
    division = _division_for_team(repo, team)
    season = _season_for_division(repo, division)
    if shirt_number is not None:
        taken = repo.store.query_one(
            "SELECT id FROM registrations WHERE team_id = ? AND season_id = ?"
            " AND shirt_number = ? AND status IN ('pending','approved')",
            (team_id, int(season["id"]), shirt_number),
        )
        if taken is not None:
            raise RefusalError("shirt_taken", f"shirt {shirt_number} already taken on this team")
    with repo.store.transaction():
        row = repo.create(
            "registration",
            {
                "player_id": player_id, "team_id": team_id,
                "season_id": int(season["id"]), "registered_on": registered_on,
                "eligible_from": registered_on,
                "shirt_number": shirt_number,
                "consent_recorded": consent_recorded,
            },
            actor=actor, at=at, status="pending",
        )
        _refresh_team_counts(repo, team_id, at=at)
        return row


def decide_registration(
    repo: Repository, registration_id: int, *, approve: bool, actor: str, at: str,
    reason: str = "",
) -> Row:
    with repo.store.transaction():
        row = repo.get("registration", registration_id)
        if row["status"] != "pending":
            raise RefusalError(
                "registration_not_pending",
                f"registration is {row['status']}, only pending can be decided",
            )
        if approve:
            division = _division_for_team(repo, repo.get("team", int(row["team_id"])))
            if division["min_age"] is not None and int(division["min_age"]) < 18:
                if not row["consent_recorded"]:
                    raise RefusalError(
                        "consent_missing",
                        "youth division registration needs recorded guardian consent",
                    )
            updated = repo.transition("registration", registration_id, "approved",
                                      actor=actor, at=at, domain=True)
        else:
            require_reason(reason)
            updated = repo.transition("registration", registration_id, "rejected",
                                      actor=actor, at=at, reason=reason, domain=True)
        _refresh_team_counts(repo, int(row["team_id"]), at=at)
        return updated


def release_player(
    repo: Repository, registration_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        row = repo.get("registration", registration_id)
        updated = repo.transition("registration", registration_id, "released",
                                  actor=actor, at=at, reason=reason, domain=True)
        _refresh_team_counts(repo, int(row["team_id"]), at=at)
        return updated


def squad(repo: Repository, team_id: int, *, season_id: int) -> list[Row]:
    """Approved squad with ages on the season start date, shirt order."""
    season = repo.get("season", season_id)
    starts = parse_date(str(season["starts_on"]))
    rows = repo.store.query(
        "SELECT r.id AS registration_id, r.shirt_number, r.status,"
        " p.id AS player_id, p.full_name, p.date_of_birth, p.position"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
        " ORDER BY r.shirt_number IS NULL, r.shirt_number, p.full_name",
        (team_id, season_id),
    )
    for row in rows:
        row["age_at_season_start"] = age_on(parse_date(str(row["date_of_birth"])), starts)
    return rows


def roster_status(repo: Repository, team_id: int, *, season_id: int) -> dict[str, object]:
    team = repo.get("team", team_id)
    division = _division_for_team(repo, team)
    counts = repo.store.query_one(
        "SELECT SUM(status = 'approved') AS approved, SUM(status = 'pending') AS pending"
        " FROM registrations WHERE team_id = ? AND season_id = ?",
        (team_id, season_id),
    ) or {}
    approved = int(counts.get("approved") or 0)
    return {
        "team_id": team_id,
        "team": team["name"],
        "approved": approved,
        "pending": int(counts.get("pending") or 0),
        "roster_min": int(division["roster_min"]),
        "roster_max": int(division["roster_max"]),
        "meets_minimum": approved >= int(division["roster_min"]),
        "places_left": int(division["roster_max"]) - approved,
    }


def _refresh_team_counts(repo: Repository, team_id: int, *, at: str) -> None:
    count = repo.store.scalar(
        "SELECT COUNT(*) FROM registrations WHERE team_id = ? AND status = 'approved'",
        (team_id,),
    )
    repo.set_derived("team", team_id, {"registered_players": int(count or 0)}, at=at)
