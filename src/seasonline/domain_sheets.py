"""Team-sheet workflow: submit, lock and withdraw a matchday sheet.

Submission judges shape only -- counts, duplicates, captain, formation
-- so a sheet can be lodged while a clearance is still pending; the
kickoff lineup check (and locking, which runs it) judges whether every
named player may actually play.  One sheet per team per fixture, and a
locked sheet is the record the substitution rules reason over.
"""

from __future__ import annotations

from seasonline.errors import RefusalError, StorageError, require_status
from seasonline.matchday_changes import (
    ChangeState,
    SubstitutionLimits,
    apply_change,
    validate_change,
)
from seasonline.matchday_sheets import (
    SheetLimits,
    format_player_ids,
    parse_player_ids,
    validate_sheet_shape,
)
from seasonline.repository import Repository, atomic
from seasonline.sheets_locking import (
    fixture_for_team,
    lineup_check,
    lock_team_sheet,
    require_playing_team,
    sheet_for,
    withdraw_team_sheet,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date

MAX_BENCH_NAMED = 7

__all__ = ["lineup_check", "lock_team_sheet", "require_playing_team",
           "sheet_for", "withdraw_team_sheet"]
FULL_SIDE_STARTERS = 11


def sheet_limits(division: Row) -> SheetLimits:
    """Sheet limits from a division row, refusing incoherent rosters."""
    roster_min = int(division["roster_min"])
    roster_max = int(division["roster_max"])
    if roster_max < roster_min:
        raise RefusalError("division_roster_incoherent",
            f"roster_max {roster_max} below roster_min {roster_min}")
    return SheetLimits(min_starters=roster_min, max_starters=min(FULL_SIDE_STARTERS, roster_max),
                       max_bench=MAX_BENCH_NAMED)


@atomic("submit_team_sheet")
def submit_team_sheet(repo: Repository, fixture_id: int, *, team_id: int, starters: str,
    submitted_on: str, actor: str, at: str, substitutes: str = "",
    captain_player_id: int | None = None, formation: str | None = None, notes: str = "") -> Row:
    """Lodge one team's sheet for a submitted_fixture, shape judged exactly."""
    parse_date(submitted_on, field="submitted_on")
    submitted_fixture, submitted_division = fixture_for_team(repo, fixture_id, team_id)
    require_status(submitted_fixture, ("scheduled", "confirmed"),
                   "fixture_not_sheetable", "fixture")
    if submitted_on > str(submitted_fixture["scheduled_on"]):
        raise RefusalError("sheet_submitted_late",
            f"sheet submitted {submitted_on} after submitted_fixture "
            f"{submitted_fixture['scheduled_on']}")
    starter_ids = parse_player_ids(starters, field="starters")
    bench_ids = parse_player_ids(substitutes, field="substitutes")
    shape = validate_sheet_shape(starter_ids, bench_ids, captain_player_id,
                                 formation, sheet_limits(submitted_division))
    shape.require_ok("sheet_shape_invalid")
    if shape.squad_size > int(submitted_division["roster_max"]):
        raise RefusalError("sheet_squad_over_roster", f"squad {shape.squad_size} over roster_max "
            f"{submitted_division['roster_max']}")
    payload = {"fixture_id": fixture_id, "team_id": team_id,
               "submitted_on": submitted_on, "formation": shape.formation,
               "captain_player_id": captain_player_id, "starters": format_player_ids(starter_ids),
               "substitutes": format_player_ids(bench_ids) or None, "notes": notes or None}
    existing = sheet_for(repo, fixture_id, team_id)
    if existing is not None and existing["status"] != "withdrawn":
        raise RefusalError("sheet_already_submitted",
            f"team {team_id} already has a {existing['status']} sheet")
    if existing is not None:
        # A withdrawn sheet is corrected by resubmission on the same
        # row, so the audit trail keeps the whole lodging history.
        repo.update("team-sheet", int(existing["id"]), payload, actor=actor, at=at)
        return repo.domain_transition("team-sheet", int(existing["id"]), "submitted", actor, at)
    return repo.create("team-sheet", payload, actor=actor, at=at, status="submitted")


def _stored_substitution_ids(detail: str) -> tuple[int, int]:
    """Player ids from a stored substitution detail, refusing corrupt rows.

    The detail is written by ``record_substitution`` as ``off=<id>
    on=<id>``; anything else in storage is corruption, so it refuses
    typed (``substitution_detail_malformed``) instead of leaking a bare
    ``KeyError``/``ValueError`` or guessing a player.
    """
    detail_parts = dict(part.split("=", 1) for part in detail.split() if "=" in part)
    try:
        return int(detail_parts["off"]), int(detail_parts["on"])
    except (KeyError, ValueError):
        raise StorageError("substitution_detail_malformed",
            f"stored substitution detail {detail!r} lacks integer off=/on= ids") from None


def _change_state(repo: Repository, sheet: Row, fixture_id: int,
                  team_id: int, match_minutes: int) -> ChangeState:
    """Current substitution state from the locked sheet and its events."""
    state = ChangeState(on_pitch=parse_player_ids(str(sheet["starters"]), field="starters"),
        bench=parse_player_ids(sheet["substitutes"], field="substitutes"))
    events = repo.store.query("SELECT minute, detail FROM match_events WHERE fixture_id = ?"
        " AND team_id = ? AND event_type = 'substitution'"
        " AND status != 'void' ORDER BY minute, id", (fixture_id, team_id))
    for event in events:
        stored_off_id, stored_on_id = _stored_substitution_ids(str(event["detail"] or ""))
        state = apply_change(state, off_id=stored_off_id, on_id=stored_on_id,
            minute=int(event["minute"]),
            limits=SubstitutionLimits(rolling=True, max_substitutions=99, max_windows=99,
                                      match_minutes=match_minutes))
    return state


@atomic("record_substitution")
def record_substitution(repo: Repository, fixture_id: int, *, team_id: int,
    off_player_id: int, on_player_id: int, minute: int, actor: str,
    at: str, rolling: bool = False) -> Row:
    """Record one substitution against the team's locked substitution_sheet.

    The substitution_sheet must be locked (the lineup was judged eligible), the
    substitution_fixture confirmed or played, and the change legal under the
    substitution_division match length with the standard five-change, three-window
    limits unless the competition plays rolling substitutions.
    """
    substitution_fixture, substitution_division = fixture_for_team(repo, fixture_id, team_id)
    require_status(substitution_fixture, ("confirmed", "played"), "fixture_not_in_play", "fixture")
    substitution_sheet = sheet_for(repo, fixture_id, team_id)
    if substitution_sheet is None or substitution_sheet["status"] != "locked":
        raise RefusalError("sheet_not_locked",
            "substitutions need a locked team substitution_sheet for this substitution_fixture")
    limits = SubstitutionLimits(
        match_minutes=int(substitution_division["match_minutes"]), rolling=rolling)
    verdict = validate_change(_change_state(repo, substitution_sheet, fixture_id, team_id,
                      int(substitution_division["match_minutes"])),
        off_id=off_player_id, on_id=on_player_id, minute=minute, limits=limits)
    verdict.require_ok("substitution_not_legal")
    return repo.create("match-event",
        {"fixture_id": fixture_id, "team_id": team_id,
         "player_id": on_player_id, "event_type": "substitution", "minute": minute,
         "detail": f"off={off_player_id} on={on_player_id}"}, actor=actor, at=at, status="recorded")
