"""Result recording: played, forfeited, abandoned, disputed, void.

Recording a result moves the fixture to ``played`` and stamps the derived
score columns in the same transaction.  A disputed result still counts in
the table until voided (the match happened); a void result removes the
fixture from the table and returns it to ``scheduled`` for replay.  Forfeits
use the season's configured forfeit score, never an operator-typed one.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


def _season_for_fixture(repo: Repository, fixture: Row) -> Row:
    division = repo.get("division", int(fixture["division_id"]))
    return repo.get("season", int(division["season_id"]))


def record_result(
    repo: Repository, fixture_id: int, *, home_score: int, away_score: int,
    recorded_on: str, actor: str, at: str, attendance: int | None = None,
    home_half_score: int | None = None, away_half_score: int | None = None,
    notes: str = "",
) -> Row:
    parse_date(recorded_on, field="recorded_on")
    if home_score < 0 or away_score < 0:
        raise InputError("score_negative", "scores must not be negative")
    if home_half_score is not None and home_half_score > home_score:
        raise InputError("half_score", "half-time score cannot exceed full-time score")
    if away_half_score is not None and away_half_score > away_score:
        raise InputError("half_score", "half-time score cannot exceed full-time score")
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed"):
            raise RefusalError("fixture_not_playable",
                               f"fixture is {fixture['status']}, result cannot be recorded")
        if recorded_on < str(fixture["scheduled_on"]):
            raise RefusalError("result_before_fixture",
                               "result recorded before the fixture date")
        result = repo.create(
            "result",
            {
                "fixture_id": fixture_id, "home_score": home_score,
                "away_score": away_score, "home_half_score": home_half_score,
                "away_half_score": away_half_score, "attendance": attendance,
                "recorded_on": recorded_on, "notes": notes or None,
            },
            actor=actor, at=at, status="recorded",
        )
        repo.set_derived("fixture", fixture_id,
                         {"home_score": home_score, "away_score": away_score}, at=at)
        repo.transition("fixture", fixture_id, "played", actor=actor, at=at, domain=True)
        return result


def record_event(
    repo: Repository, fixture_id: int, *, team_id: int, event_type: str, minute: int,
    actor: str, at: str, player_id: int | None = None, detail: str = "",
) -> Row:
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed", "played"):
            raise RefusalError("fixture_no_events", f"fixture is {fixture['status']}")
        if team_id not in (fixture["home_team_id"], fixture["away_team_id"]):
            raise RefusalError("event_team", "event team is not playing this fixture")
        if player_id is not None:
            registered = repo.store.query_one(
                "SELECT id FROM registrations WHERE player_id = ? AND team_id = ?"
                " AND status = 'approved'",
                (player_id, team_id),
            )
            if registered is None:
                raise RefusalError(
                    "event_player_unregistered",
                    "player has no approved registration with that team",
                )
        return repo.create(
            "match-event",
            {
                "fixture_id": fixture_id, "team_id": team_id, "player_id": player_id,
                "event_type": event_type, "minute": minute, "detail": detail or None,
            },
            actor=actor, at=at, status="recorded",
        )


def verify_result(repo: Repository, result_id: int, *, actor: str, at: str) -> Row:
    with repo.store.transaction():
        result = repo.get("result", result_id)
        if result["status"] not in ("recorded", "disputed"):
            raise RefusalError("result_not_verifiable", f"result is {result['status']}")
        return repo.transition("result", result_id, "verified",
                               actor=actor, at=at, domain=True)


def dispute_result(
    repo: Repository, result_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        result = repo.get("result", result_id)
        if result["status"] not in ("recorded", "verified"):
            raise RefusalError("result_not_disputable", f"result is {result['status']}")
        return repo.transition("result", result_id, "disputed",
                               actor=actor, at=at, reason=reason, domain=True)


def void_result(
    repo: Repository, result_id: int, *, actor: str, at: str, reason: str
) -> Row:
    """Void a result and return the fixture to scheduled for replay."""
    require_reason(reason)
    with repo.store.transaction():
        result = repo.get("result", result_id)
        if result["status"] == "void":
            raise RefusalError("result_already_void", "result is already void")
        fixture_id = int(result["fixture_id"])
        updated = repo.transition("result", result_id, "void",
                                  actor=actor, at=at, reason=reason, domain=True)
        # The fixture lifecycle has no played -> scheduled edge in the generic
        # table; replay is a domain decision, recorded in the audit detail.
        repo.store.execute(
            "UPDATE fixtures SET status = 'scheduled', home_score = NULL,"
            " away_score = NULL, updated_at = ? WHERE id = ?",
            (at, fixture_id),
        )
        repo.store.audit(actor=actor, action="fixture-replay", entity="fixture",
                         entity_id=fixture_id, detail={"reason": reason}, at=at)
        return updated


def forfeit_fixture(
    repo: Repository, fixture_id: int, *, forfeiting_team_id: int,
    recorded_on: str, actor: str, at: str, reason: str,
) -> Row:
    require_reason(reason)
    parse_date(recorded_on, field="recorded_on")
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed"):
            raise RefusalError("fixture_not_forfeitable", f"fixture is {fixture['status']}")
        if forfeiting_team_id not in (fixture["home_team_id"], fixture["away_team_id"]):
            raise RefusalError("forfeit_team", "forfeiting team is not in this fixture")
        season = _season_for_fixture(repo, fixture)
        home_forfeits = forfeiting_team_id == fixture["home_team_id"]
        home_score = int(season["forfeit_home_score"] if home_forfeits
                         else season["forfeit_away_score"])
        away_score = int(season["forfeit_away_score"] if home_forfeits
                         else season["forfeit_home_score"])
        result = repo.create(
            "result",
            {
                "fixture_id": fixture_id, "home_score": home_score,
                "away_score": away_score, "recorded_on": recorded_on,
                "notes": f"forfeit: {reason}",
            },
            actor=actor, at=at, status="verified",
        )
        repo.set_derived("fixture", fixture_id,
                         {"home_score": home_score, "away_score": away_score}, at=at)
        repo.transition("fixture", fixture_id, "forfeited",
                        actor=actor, at=at, reason=reason, domain=True)
        return result


def abandon_fixture(
    repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed"):
            raise RefusalError("fixture_not_abandonable", f"fixture is {fixture['status']}")
        return repo.transition("fixture", fixture_id, "abandoned",
                               actor=actor, at=at, reason=reason, domain=True)
