"""Lineup eligibility, locking and withdrawal for team sheets.

Split from ``domain_sheets`` at the locking seam: submission shape
and substitution rules stay there, while the kickoff facts query,
the lineup verdict and the lock/withdraw transitions live here.
``domain_sheets`` re-exports the three verbs so bindings keep one
import home.
"""

from __future__ import annotations

from seasonline.errors import RefusalError, require_status
from seasonline.matchday_sheets import (
    PlayerKickoffFacts,
    lineup_eligibility,
    parse_player_ids,
)
from seasonline.repository import Repository, atomic
from seasonline.store import Row

__all__ = ["fixture_for_team", "lineup_check", "lock_team_sheet",
           "require_playing_team", "sheet_for", "withdraw_team_sheet"]


def require_playing_team(fixture: Row, team_id: int, code: str) -> None:
    """Refuse unless ``team_id`` is one of the fixture's two teams."""
    if team_id not in Repository.fixture_team_ids(fixture):
        raise RefusalError(code, f"team {team_id} is not playing this fixture")


def fixture_for_team(repo: Repository, fixture_id: int,
                      team_id: int) -> tuple[Row, Row]:
    """Fixture and division, refusing a team that is not playing."""
    fixture, division = repo.fixture_and_division(fixture_id)
    require_playing_team(fixture, team_id, "sheet_team_not_playing")
    return fixture, division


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

    covering_rows = repo.store.query(
        select_covering + json_in("player_id"),
        (fixture_on, fixture_on, bound_ids))
    return {int(row["player_id"]) for row in covering_rows}


def lineup_check(repo: Repository, fixture_id: int, *, team_id: int) -> dict[str, object]:
    """Kickoff eligibility verdict for one team's checked_sheet on a checked_fixture."""
    checked_fixture, checked_division = fixture_for_team(repo, fixture_id, team_id)
    fixture_on = str(checked_fixture["scheduled_on"])
    checked_sheet = sheet_for(repo, fixture_id, team_id)
    base: dict[str, object] = {"fixture_id": fixture_id, "team_id": team_id,
                               "fixture_on": fixture_on}
    if checked_sheet is None:
        return {**base, "sheet_status": None, "ok": False,
                "eligible_ids": [],
                "blockers": [{"player_id": None, "code": "sheet_missing"}]}
    starter_ids = parse_player_ids(str(checked_sheet["starters"]), field="starters")
    bench_ids = parse_player_ids(checked_sheet["substitutes"], field="substitutes")
    verdict = lineup_eligibility(
        _kickoff_facts(repo, starter_ids + bench_ids, team_id=team_id,
                       season_id=int(checked_division["season_id"]),
                       fixture_on=fixture_on),
        fixture_on)
    return {**base, "sheet_status": checked_sheet["status"],
            "sheet_id": int(checked_sheet["id"]), "ok": verdict.ok,
            "starters": list(starter_ids), "substitutes": list(bench_ids),
            "eligible_ids": list(verdict.eligible_ids),
            "blockers": [{"player_id": pid, "code": code}
                         for pid, code in verdict.blockers]}


@atomic("lock_team_sheet")
def lock_team_sheet(repo: Repository, sheet_id: int, *, actor: str, at: str) -> Row:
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
        blocker_rows = blockers if isinstance(blockers, list) else []
        detail = "; ".join(
            f"{entry['player_id']}:{entry['code']}"
            for entry in blocker_rows if isinstance(entry, dict))
        raise RefusalError("sheet_lineup_ineligible", detail)
    return repo.transition_from("team-sheet", sheet_id, ("submitted",),
                                "sheet_not_lockable", "locked", actor, at)


@atomic("withdraw_team_sheet", reason=True)
def withdraw_team_sheet(repo: Repository, sheet_id: int, *, actor: str,
                        at: str, reason: str) -> Row:
    """Withdraw a submitted or locked sheet, reason recorded.

    A corrected sheet is resubmitted on the same row afterwards, so
    the audit trail keeps the whole lodging history for the pair.
    """
    return repo.transition_from("team-sheet", sheet_id,
                                ("submitted", "locked"),
                                "sheet_not_withdrawable", "withdrawn", actor, at, reason=reason)
