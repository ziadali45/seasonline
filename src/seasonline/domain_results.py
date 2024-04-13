"""Result recording: played, forfeited, abandoned, disputed, void.

Recording a result moves the fixture to ``played`` and stamps the derived
score columns in the same transaction.  A disputed result still counts in
the table until voided (the match happened); a void result removes the
fixture from the table and returns it to ``scheduled`` for replay.  Forfeits
use the season's configured forfeit score, never an operator-typed one.
"""

from __future__ import annotations

from seasonline import domain_season
from seasonline.errors import InputError, RefusalError
from seasonline.matchday_changes import ConfirmationState, confirmation_state
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date


def _require_scores(home_score: int, away_score: int) -> None:
    if home_score < 0 or away_score < 0:
        raise InputError("score_negative", "scores must not be negative")


def _set_fixture_score(repo: Repository, fixture_id: int, home_score: int,
                       away_score: int, at: str) -> None:
    repo.set_derived("fixture", fixture_id,
                     {"home_score": home_score, "away_score": away_score},
                     at=at)


def _state_for(result: Row, on: str, field: str = "as_of") -> ConfirmationState:
    """Confirmation state for a stored result at an ISO date."""
    return confirmation_state(
        str(result["status"]),
        parse_date(str(result["recorded_on"]), field="recorded_on"),
        parse_date(on, field=field))


@atomic("record_result")
def record_result(
    repo: Repository, fixture_id: int, *, home_score: int, away_score: int,
    recorded_on: str, actor: str, at: str, attendance: int | None = None,
    home_half_score: int | None = None, away_half_score: int | None = None,
    notes: str = "", ) -> Row:
    parse_date(recorded_on, field="recorded_on")
    _require_scores(home_score, away_score)
    if home_half_score is not None and home_half_score > home_score:
        raise InputError("half_score", "half-time score cannot exceed full-time score")
    if away_half_score is not None and away_half_score > away_score:
        raise InputError("half_score", "half-time score cannot exceed full-time score")
    fixture, result_division = repo.fixture_and_division(fixture_id)
    if fixture["status"] not in ("scheduled", "confirmed"):
        raise RefusalError("fixture_not_playable",
                           f"fixture is {fixture['status']}, result cannot be recorded")
    domain_season.require_phase(repo, int(result_division["season_id"]),
                                domain_season.PLAYING_PHASES)
    if recorded_on < str(fixture["scheduled_on"]):
        raise RefusalError("result_before_fixture",
                           "result recorded before the fixture date")
    recorded_result = repo.create(
        "result",
        { "fixture_id": fixture_id, "home_score": home_score,
            "away_score": away_score, "home_half_score": home_half_score,
            "away_half_score": away_half_score, "attendance": attendance,
            "recorded_on": recorded_on, "notes": notes or None,},
        actor=actor, at=at, status="recorded",
    )
    _set_fixture_score(repo, fixture_id, home_score, away_score, at)
    repo.domain_transition("fixture", fixture_id, "played", actor, at)
    return recorded_result


@atomic("record_event")
def record_event(
    repo: Repository, fixture_id: int, *, team_id: int, event_type: str, minute: int,
    actor: str, at: str, player_id: int | None = None, detail: str = "", ) -> Row:
    fixture = repo.fixture_in_status(fixture_id,
                                 ("scheduled", "confirmed", "played"),
                                 "fixture_no_events")
    if team_id not in Repository.fixture_team_ids(fixture):
        raise RefusalError("event_team", "event team is not playing this fixture")
    if player_id is not None:
        registered = repo.store.query_one(
            "SELECT id FROM registrations WHERE player_id = ? AND team_id = ?"
            " AND status = 'approved'",
            (player_id, team_id),
        )
        if registered is None:
            raise RefusalError("event_player_unregistered",
                "player has no approved registration with that team",
            )
    return repo.create("match-event",
        { "fixture_id": fixture_id, "team_id": team_id, "player_id": player_id,
            "event_type": event_type, "minute": minute, "detail": detail or None,},
        actor=actor, at=at, status="recorded",
    )


@atomic("verify_result")
def verify_result(repo: Repository, result_id: int, *, actor: str, at: str) -> Row:
    return repo.transition_from("result", result_id, ("recorded", "disputed"),
                                "result_not_verifiable", "verified", actor, at)


@atomic("dispute_result", reason=True)
def dispute_result(repo: Repository, result_id: int, *, actor: str, at: str, reason: str) -> Row:
    return repo.transition_from("result", result_id, ("recorded", "verified"),
                                "result_not_disputable", "disputed", actor, at,reason=reason)


@atomic("void_result", reason=True)
def void_result(repo: Repository, result_id: int, *, actor: str, at: str, reason: str) -> Row:
    """Void a voided_result and return the fixture to scheduled for replay."""
    voided_result = repo.get("result", result_id)
    if voided_result["status"] == "void":
        raise RefusalError("result_already_void", "result is already void")
    fixture_id = int(voided_result["fixture_id"])
    updated = repo.domain_transition(
        "result", result_id, "void", actor, at, reason=reason
    )
    # Replay is a domain transition like any other: audited, with the
    # derived score cleared in the same transaction.
    repo.set_derived(
        "fixture", fixture_id,
        {"home_score": None, "away_score": None}, at=at,
    )
    repo.domain_transition("fixture", fixture_id, "scheduled", actor, at, reason=reason
    )
    return updated


@atomic("forfeit_fixture", reason=True)
def forfeit_fixture(
    repo: Repository, fixture_id: int, *, forfeiting_team_id: int,
    recorded_on: str, actor: str, at: str, reason: str, ) -> Row:
    parse_date(recorded_on, field="recorded_on")
    fixture = repo.fixture_in_status(fixture_id, ("scheduled", "confirmed"),
                                 "fixture_not_forfeitable")
    domain_season.require_phase(
        repo, int(repo.get("division", int(fixture["division_id"]))["season_id"]),
        domain_season.PLAYING_PHASES)
    if forfeiting_team_id not in Repository.fixture_team_ids(fixture):
        raise RefusalError("forfeit_team", "forfeiting team is not in this fixture")
    season = repo.fixture_season(int(fixture["id"]))
    home_forfeits = forfeiting_team_id == fixture["home_team_id"]
    home_score = int(season["forfeit_home_score"] if home_forfeits
                     else season["forfeit_away_score"])
    away_score = int(season["forfeit_away_score"] if home_forfeits
                     else season["forfeit_home_score"])
    forfeit_result = repo.create(
        "result",
        { "fixture_id": fixture_id, "home_score": home_score,
            "away_score": away_score, "recorded_on": recorded_on,
            "notes": f"forfeit: {reason}",},
        actor=actor, at=at, status="verified",
    )
    _set_fixture_score(repo, fixture_id, home_score, away_score, at)
    repo.domain_transition("fixture", fixture_id, "forfeited", actor, at, reason=reason)
    return forfeit_result


@atomic("abandon_fixture", reason=True)
def abandon_fixture(repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str) -> Row:
    return repo.transition_from("fixture", fixture_id,
                                ("scheduled", "confirmed"),
                                "fixture_not_abandonable", "abandoned", actor, at,reason=reason)


def result_confirmation(repo: Repository, result_id: int, *,as_of: str) -> dict[str, object]:
    """Confirmation workflow state for one confirmed_result at ``as_of``."""
    confirmed_result = repo.get("result", result_id)
    state = _state_for(confirmed_result, as_of)
    return {"result_id": result_id, "fixture_id": confirmed_result["fixture_id"],
            "status": state.status, "state": state.state,
            "recorded_on": confirmed_result["recorded_on"], "as_of": as_of,
            "confirm_by": state.confirm_by.isoformat(),
            "dispute_by": state.dispute_by.isoformat(),
            "can_confirm": state.can_confirm,
            "can_dispute": state.can_dispute,
            "can_correct": state.can_correct,
            "days_since_recorded": state.days_since_recorded}


@atomic("correct_result", reason=True)
def correct_result(
    repo: Repository, result_id: int, *, home_score: int, away_score: int,
    corrected_on: str, actor: str, at: str, reason: str) -> Row:
    """Correct a score inside the dispute window, with a reason.

    The fixture derived score moves in the same transaction.  A
    verified corrected_result returns to disputed for re-verification; recorded
    and disputed results keep their status.  The correction is
    appended to the corrected_result notes so the original stays visible.
    """
    _require_scores(home_score, away_score)
    corrected_result = repo.get("result", result_id)
    state = _state_for(corrected_result, corrected_on, field="corrected_on")
    if not state.can_correct:
        raise RefusalError("result_correction_closed",
            f"result is {state.state}; correction closed {state.dispute_by}")
    if (home_score, away_score) == (int(corrected_result["home_score"]),
                                    int(corrected_result["away_score"])):
        raise RefusalError("result_correction_unchanged",
                           "corrected score equals the recorded score")
    for half, full in ((corrected_result["home_half_score"], home_score),
                       (corrected_result["away_half_score"], away_score)):
        if half is not None and int(half) > full:
            raise RefusalError("half_score_exceeds_corrected",
                "half-time score exceeds the corrected full-time score")
    note = f"corrected {corrected_on}: {reason.strip()}"
    notes = f"{corrected_result['notes']}; {note}" if corrected_result["notes"] else note
    repo.update("result", result_id,
                {"home_score": home_score, "away_score": away_score,
                 "notes": notes}, actor=actor, at=at)
    _set_fixture_score(repo, int(corrected_result["fixture_id"]), home_score,
                       away_score, at)
    if corrected_result["status"] == "verified":
        return repo.domain_transition(
            "result", result_id, "disputed", actor, at, reason=reason)
    return repo.get("result", result_id)
