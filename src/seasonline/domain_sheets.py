"""Team-sheet workflow: submit, lock and withdraw a matchday sheet.

Submission judges shape only -- counts, duplicates, captain, formation
-- so a sheet can be lodged while a clearance is still pending; the
kickoff lineup check (and locking, which runs it) judges whether every
named player may actually play.  One sheet per team per fixture, and a
locked sheet is the record the substitution rules reason over.
"""

from __future__ import annotations

from seasonline.errors import RefusalError, require_status
from seasonline.matchday_sheets import (
    PlayerKickoffFacts,
    SheetLimits,
    format_player_ids,
    lineup_eligibility,
    parse_player_ids,
    validate_sheet_shape,
)
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date

MAX_BENCH_NAMED = 7
FULL_SIDE_STARTERS = 11


def sheet_limits(division: Row) -> SheetLimits:
    """Sheet limits from a division row, refusing incoherent rosters."""
    roster_min = int(division["roster_min"])
    roster_max = int(division["roster_max"])
    if roster_max < roster_min:
        raise RefusalError(
            "division_roster_incoherent",
            f"roster_max {roster_max} below roster_min {roster_min}")
    return SheetLimits(min_starters=roster_min,
                       max_starters=min(FULL_SIDE_STARTERS, roster_max),
                       max_bench=MAX_BENCH_NAMED)


def require_playing_team(fixture: Row, team_id: int, code: str) -> None:
    """Refuse unless ``team_id`` is one of the fixture's two teams."""
    if team_id not in Repository.fixture_team_ids(fixture):
        raise RefusalError(code, f"team {team_id} is not playing this fixture")


@atomic("submit_team_sheet")
def submit_team_sheet(
    repo: Repository, fixture_id: int, *, team_id: int, starters: str,
    submitted_on: str, actor: str, at: str, substitutes: str = "",
    captain_player_id: int | None = None, formation: str | None = None,
    notes: str = "") -> Row:
    """Lodge one team's sheet for a fixture, shape judged exactly."""
    parse_date(submitted_on, field="submitted_on")
    fixture, division = repo.fixture_and_division(fixture_id)
    if fixture["status"] not in ("scheduled", "confirmed"):
        raise RefusalError("fixture_not_sheetable",
                           f"fixture is {fixture['status']}")
    require_playing_team(fixture, team_id, "sheet_team_not_playing")
    if submitted_on > str(fixture["scheduled_on"]):
        raise RefusalError(
            "sheet_submitted_late",
            f"sheet submitted {submitted_on} after fixture "
            f"{fixture['scheduled_on']}")
    starter_ids = parse_player_ids(starters, field="starters")
    bench_ids = parse_player_ids(substitutes, field="substitutes")
    shape = validate_sheet_shape(starter_ids, bench_ids, captain_player_id,
                                 formation, sheet_limits(division))
    if not shape.ok:
        raise RefusalError("sheet_shape_invalid",
                           "; ".join(shape.blockers))
    if shape.squad_size > int(division["roster_max"]):
        raise RefusalError(
            "sheet_squad_over_roster",
            f"squad {shape.squad_size} over roster_max "
            f"{division['roster_max']}")
    return repo.create(
        "team-sheet",
        {"fixture_id": fixture_id, "team_id": team_id,
         "submitted_on": submitted_on, "formation": shape.formation,
         "captain_player_id": captain_player_id,
         "starters": format_player_ids(starter_ids),
         "substitutes": format_player_ids(bench_ids) or None,
         "notes": notes or None},
        actor=actor, at=at, status="submitted")


def sheet_for(repo: Repository, fixture_id: int, team_id: int) -> Row | None:
    """The sheet one team lodged for a fixture, if any."""
    return repo.store.query_one(
        "SELECT * FROM team_sheets WHERE fixture_id = ? AND team_id = ?",
        (fixture_id, team_id))


def _kickoff_facts(repo: Repository, player_ids: tuple[int, ...], *,
                   team_id: int, season_id: int,
                   fixture_on: str) -> tuple[PlayerKickoffFacts, ...]:
    """Registration, suspension and clearance facts for named players.

    Four set-based reads (players, registrations, suspensions,
    clearances) keyed by json_each id lists -- never a query per
    player, however large the sheet.
    """
    from seasonline.repository import json_ids
    from seasonline.sql_shapes import json_in

    bound_ids = json_ids(player_ids)
    players = {int(row["id"]): row for row in repo.store.query(
        "SELECT id, status FROM players WHERE " + json_in("id"),
        (bound_ids,))}
    registrations = {int(row["player_id"]): row for row in repo.store.query(
        "SELECT player_id, status, eligible_from, eligible_until"
        " FROM registrations WHERE team_id = ? AND season_id = ? AND "
        + json_in("player_id"), (team_id, season_id, bound_ids))}
    suspended = _covering_ids(
        repo, "SELECT player_id FROM suspensions WHERE status = 'active'"
        " AND starts_on <= ? AND (ends_on IS NULL OR ends_on >= ?) AND ",
        fixture_on, bound_ids)
    cleared = _covering_ids(
        repo, "SELECT player_id FROM medical_clearances"
        " WHERE status = 'valid' AND cleared_on <= ?"
        " AND expires_on >= ? AND ", fixture_on, bound_ids)
    facts: list[PlayerKickoffFacts] = []
    for player_id in player_ids:
        player = players.get(player_id)
        registration = registrations.get(player_id) or {}
        facts.append(PlayerKickoffFacts(
            player_id=player_id,
            player_status=str(player["status"]) if player else "missing",
            registration_status=registration.get("status"),
            eligible_from=registration.get("eligible_from"),
            eligible_until=registration.get("eligible_until"),
            suspended_on=player_id in suspended,
            clearance_valid=player_id in cleared))
    return tuple(facts)


def _covering_ids(repo: Repository, select_covering: str, fixture_on: str,
                  bound_ids: str) -> set[int]:
    """Player ids whose dated record covers the fixture date.

    The caller spells the fixed table/status/window fragment; the date
    binds twice (window start and end) and the id list binds as one
    json_each parameter, identically for suspensions and clearances.
    """
    from seasonline.sql_shapes import json_in

    rows = repo.store.query(
        select_covering + json_in("player_id"),
        (fixture_on, fixture_on, bound_ids))
    return {int(row["player_id"]) for row in rows}


def lineup_check(repo: Repository, fixture_id: int, *,
                 team_id: int) -> dict[str, object]:
    """Kickoff eligibility verdict for one team's sheet on a fixture."""
    fixture, division = repo.fixture_and_division(fixture_id)
    require_playing_team(fixture, team_id, "sheet_team_not_playing")
    fixture_on = str(fixture["scheduled_on"])
    sheet = sheet_for(repo, fixture_id, team_id)
    base: dict[str, object] = {"fixture_id": fixture_id, "team_id": team_id,
                               "fixture_on": fixture_on}
    if sheet is None:
        return {**base, "sheet_status": None, "ok": False,
                "eligible_ids": [],
                "blockers": [{"player_id": None, "code": "sheet_missing"}]}
    starter_ids = parse_player_ids(str(sheet["starters"]), field="starters")
    bench_ids = parse_player_ids(sheet["substitutes"], field="substitutes")
    verdict = lineup_eligibility(
        _kickoff_facts(repo, starter_ids + bench_ids, team_id=team_id,
                       season_id=int(division["season_id"]),
                       fixture_on=fixture_on),
        fixture_on)
    return {**base, "sheet_status": sheet["status"],
            "sheet_id": int(sheet["id"]), "ok": verdict.ok,
            "starters": list(starter_ids), "substitutes": list(bench_ids),
            "eligible_ids": list(verdict.eligible_ids),
            "blockers": [{"player_id": pid, "code": code}
                         for pid, code in verdict.blockers]}


@atomic("lock_team_sheet")
def lock_team_sheet(repo: Repository, sheet_id: int, *, actor: str,
                    at: str) -> Row:
    """Lock a submitted sheet once every named player may play.

    Locking is the point of no return for the lineup: eligibility is
    judged at the fixture date, and any blocker refuses the lock with
    the player codes spelled out, leaving the sheet submitted so it
    can be withdrawn and resubmitted corrected.
    """
    sheet = repo.get("team-sheet", sheet_id)
    require_status(sheet, ("submitted",), "sheet_not_lockable", "team-sheet")
    verdict = lineup_check(repo, int(sheet["fixture_id"]),
                           team_id=int(sheet["team_id"]))
    if not verdict["ok"]:
        blockers = verdict["blockers"]
        detail = "; ".join(
            f"{entry['player_id']}:{entry['code']}"
            for entry in blockers if isinstance(entry, dict))
        raise RefusalError("sheet_lineup_ineligible", detail)
    return repo.transition_from("team-sheet", sheet_id, ("submitted",),
                                "sheet_not_lockable", "locked", actor, at)


@atomic("withdraw_team_sheet", reason=True)
def withdraw_team_sheet(repo: Repository, sheet_id: int, *, actor: str,
                        at: str, reason: str) -> Row:
    """Withdraw a submitted or locked sheet, reason recorded.

    Withdrawal frees the fixture/team pair only in the audit sense --
    the unique row remains, so a corrected sheet is a new submission
    after the operator voids this one through the same verb trail.
    """
    return repo.transition_from("team-sheet", sheet_id,
                                ("submitted", "locked"),
                                "sheet_not_withdrawable", "withdrawn",
                                actor, at, reason=reason)
