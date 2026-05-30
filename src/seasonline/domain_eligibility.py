"""Registration and eligibility rules.

A player may hold one approved registration per season.  Registration is
refused outside the season window, outside the division age band (age on the
season start date), beyond the roster maximum, or while the player is
suspended on the registration date.  Every refusal is typed; eligibility
checks return the full reason list so a secretary sees all blockers at once.
"""

from __future__ import annotations

from datetime import date

from seasonline.board_shapes import team_board
from seasonline.eligibility_rules import age_band_codes
from seasonline.errors import RefusalError, require_reason
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    REGISTRATION_PLAYER_JOIN,
    REGISTRATION_TEAM_JOIN,
    active_suspension_clause,
)
from seasonline.store import Row
from seasonline.timeutil import age_on, parse_date

ACTIVE_REGISTRATION = ("pending", "approved")


def registration_window_dates(season: Row) -> tuple[date, date]:
    """(opens, closes) registration window dates of a season row."""
    return (parse_date(str(season["registration_opens_on"])),
            parse_date(str(season["registration_closes_on"])))


def is_youth_division(division: Row) -> bool:
    """Youth divisions require guardian consent.

    Either bound under 18 makes it youth: a max-only under-12 band is
    the natural declaration and must not slip consent.
    """
    return any(division[bound] is not None and int(division[bound]) < 18
               for bound in ("min_age", "max_age"))


def eligibility_findings(
    repo: Repository, *, player_id: int, team_id: int, on: date,
    for_transfer: bool = False) -> list[dict[str, object]]:
    """Every blocker for registering ``player_id`` with ``team_id`` on ``on``.

    Each finding carries a stable ``code`` (for scripts and batch audits)
    beside the human ``message``; ``eligibility_reasons`` is the message
    projection, so the two spellings can never disagree.  Rules are
    checked in a fixed order and never fail fast: a secretary fixing one
    blocker should not discover the next only on the following attempt.
    An empty list means the registration may proceed.
    """
    player = repo.get("player", player_id)
    _team, division, season = repo.team_context(team_id)
    eligibility_team = _team
    eligibility_findings: list[dict[str, object]] = []

    def block(code: str, message: str) -> None:
        eligibility_findings.append({"code": code, "message": message,
                         "player_id": player_id, "team_id": team_id})

    if player["status"] in ("retired", "archived"):
        block("player_status", f"player is {player['status']}")
    if eligibility_team["status"] in ("withdrawn", "archived", "suspended"):
        block("team_status", f"team is {eligibility_team['status']}")
    # Transfers move an existing registration under transfer rules, so
    # the initial registration window and the source-team clash do
    # not apply; age, roster, status and suspension still do.
    opens, eligibility_closes = registration_window_dates(season)
    if not for_transfer and on < opens:
        block("registration_not_open", f"registration opens {opens.isoformat()}")
    if not for_transfer and on > eligibility_closes:
        block("registration_closed", f"registration closed {eligibility_closes.isoformat()}")
    age = age_on(parse_date(str(player["date_of_birth"])), parse_date(str(season["starts_on"])))
    eligibility_band_messages = {"age_below_minimum":
            f"age {age} below division minimum {division['min_age']}", "age_above_maximum":
            f"age {age} above division maximum {division['max_age']}"}
    for eligibility_band_code in age_band_codes(age, division):
        block(eligibility_band_code, eligibility_band_messages[eligibility_band_code])
    eligibility_registration_clash = repo.store.query_one(
        "SELECT r.id, t.name AS team_name FROM registrations r" + REGISTRATION_TEAM_JOIN +
        " WHERE r.player_id = ? AND r.season_id = ? AND r.status IN ('pending','approved')"
        " AND r.team_id != ?", (player_id, int(season["id"]), team_id),
    )
    if not for_transfer and eligibility_registration_clash is not None:
        block("already_registered",
              f"already registered with {eligibility_registration_clash['team_name']} this season")
    eligibility_roster = repo.store.scalar_int(
        "SELECT COUNT(*) FROM registrations WHERE team_id = ? AND season_id = ?"
        " AND status IN ('pending','approved')", (team_id, int(season["id"])),
    )
    if eligibility_roster >= int(division["roster_max"]):
        block("roster_full", f"roster full at {division['roster_max']}")
    eligibility_banned = repo.store.query_one("SELECT id FROM suspensions WHERE player_id = ? AND "
        + active_suspension_clause(), (player_id, on.isoformat(), on.isoformat()),)
    if eligibility_banned is not None:
        block("player_suspended", "player is suspended on that date")
    return eligibility_findings


def eligibility_reasons(repo: Repository, *, player_id: int, team_id: int, on: date) -> list[str]:
    """All reasons a player cannot register for a team on ``on`` (empty = ok)."""
    return [str(finding["message"]) for finding in eligibility_findings(
        repo, player_id=player_id, team_id=team_id, on=on)]


def shirt_holder(repo: Repository, *, team_id: int, season_id: int, shirt_number: int,
                 exclude_registration_id: int = 0) -> int | None:
    """Registration id holding ``shirt_number`` on a team, if any.

    Registration and reinstatement ask the same question; the
    reinstatement form excludes the returning registration itself.
    """
    shirt_holder = repo.store.query_one(
        "SELECT id FROM registrations WHERE team_id = ? AND season_id = ?"
        " AND shirt_number = ? AND status IN ('pending','approved')"
        " AND id != ?", (team_id, season_id, shirt_number, exclude_registration_id))
    return int(shirt_holder["id"]) if shirt_holder is not None else None


@atomic("register_player")
def register_player(repo: Repository, *, player_id: int, team_id: int, registered_on: str,
    actor: str, at: str, shirt_number: int | None = None, consent_recorded: bool = False,) -> Row:
    on = parse_date(registered_on, field="registered_on")
    reasons = eligibility_reasons(repo, player_id=player_id, team_id=team_id, on=on)
    if reasons:
        raise RefusalError("registration_ineligible", "; ".join(reasons))
    _team, _division, register_season = repo.team_context(team_id)
    if shirt_number is not None:
        taken = shirt_holder(repo, team_id=team_id, season_id=int(register_season["id"]),
                             shirt_number=shirt_number)
        if taken is not None:
            raise RefusalError("shirt_taken", f"shirt {shirt_number} already taken on this team")
    register_row = repo.create("registration", {"player_id": player_id, "team_id": team_id,
            "season_id": int(register_season["id"]), "registered_on": registered_on,
            "eligible_from": registered_on, "shirt_number": shirt_number,
            "consent_recorded": consent_recorded,}, actor=actor, at=at, status="pending",)
    refresh_team_counts(repo, team_id, at=at)
    return register_row


@atomic("decide_registration")
def decide_registration(
    repo: Repository, registration_id: int, *, approve: bool, actor: str, at: str,
    reason: str = "",) -> Row:
    decide_row = repo.get("registration", registration_id)
    if decide_row["status"] != "pending":
        raise RefusalError("registration_not_pending",
            f"registration is {decide_row['status']}, only pending can be decided",)
    if approve:
        _team, decide_division, _season = repo.team_context(int(decide_row["team_id"]))
        decide_youth = is_youth_division(decide_division)
        if decide_youth and not decide_row["consent_recorded"]:
            raise RefusalError("consent_missing",
                "youth division registration needs recorded guardian consent",)
        decide_decided_registration = repo.domain_transition(
            "registration", registration_id, "approved", actor, at)
    if not approve:
        require_reason(reason)
        decide_decided_registration = repo.domain_transition(
            "registration", registration_id, "rejected", actor, at, reason=reason)
    refresh_team_counts(repo, int(decide_row["team_id"]), at=at)
    return decide_decided_registration


@atomic("release_player", reason=True)
def release_player(
    repo: Repository, registration_id: int, *, actor: str, at: str, reason: str) -> Row:
    release_row = repo.get("registration", registration_id)
    release_released_registration = repo.domain_transition(
        "registration", registration_id, "released", actor, at, reason=reason)
    refresh_team_counts(repo, int(release_row["team_id"]), at=at)
    return release_released_registration


def squad(repo: Repository, team_id: int, *, season_id: int) -> list[Row]:
    """Approved squad with ages on the season start date, shirt order."""
    squad_season = repo.get("season", season_id)
    squad_starts = parse_date(str(squad_season["starts_on"]))
    squad_rows = repo.store.query("SELECT r.id AS registration_id, r.shirt_number, r.status,"
        " p.id AS player_id, p.full_name, p.date_of_birth, p.position" + REGISTRATION_PLAYER_JOIN +
        " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
        " ORDER BY r.shirt_number IS NULL, r.shirt_number, p.full_name", (team_id, season_id),)
    for squad_row in squad_rows:
        squad_born = parse_date(str(squad_row["date_of_birth"]))
        squad_row["age_at_season_start"] = age_on(squad_born, squad_starts)
    return squad_rows


def roster_status(repo: Repository, team_id: int, *, season_id: int) -> dict[str, object]:
    team, division, _season = repo.team_context(team_id)
    roster_counts = repo.store.query_one(
        "SELECT SUM(status = 'approved') AS approved, SUM(status = 'pending') AS pending"
        " FROM registrations WHERE team_id = ? AND season_id = ?", (team_id, season_id),) or {}
    roster_approved = int(roster_counts.get("approved") or 0)
    return team_board(team_id, team["name"], approved=roster_approved,
        pending=int(roster_counts.get("pending") or 0),
        roster_min=int(division["roster_min"]), roster_max=int(division["roster_max"]),
        meets_minimum=roster_approved >= int(division["roster_min"]),
        places_left=int(division["roster_max"]) - roster_approved)


def refresh_team_counts(repo: Repository, team_id: int, *, at: str) -> None:
    refresh_count = repo.store.scalar_int(
        "SELECT COUNT(*) FROM registrations WHERE team_id = ? AND status = 'approved'", (team_id,),
    )
    repo.set_derived("team", team_id, {"registered_players": refresh_count}, at=at)
