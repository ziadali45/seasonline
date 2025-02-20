"""Playoff roster lock: who may play once the bracket starts.

Playoff squads freeze at a lock date.  A player is playoff-eligible
for a bracket team when their approved registration for the season was
in place on or before the lock and its eligibility window covers the
lock date; anyone registered after the lock is locked out, however
valid their league registration is.  Pending registrations never
count.  The view is read-only and batch-queried: one registration
sweep for every bracket team, grouped in memory.
"""

from __future__ import annotations

from seasonline.domain_playoffs import bracket_and_division
from seasonline.repository import Repository, json_ids
from seasonline.sql_shapes import REGISTRATION_PLAYER_JOIN, json_in
from seasonline.timeutil import parse_date


def _bracket_team_ids(repo: Repository, bracket_id: int,
                      division_id: int) -> list[int]:
    """Teams named in slots, or every active division team pre-seeding."""
    team_slots = repo.store.query(
        "SELECT home_team_id, away_team_id FROM bracket_slots"
        " WHERE bracket_id = ?", (bracket_id,))
    named = sorted({int(row[key]) for row in team_slots
                    for key in ("home_team_id", "away_team_id")
                    if row[key] is not None})
    if named:
        return named
    return [int(row["id"]) for row in repo.store.query(
        "SELECT id FROM teams WHERE division_id = ? AND status = 'active'"
        " ORDER BY name", (division_id,))]


def _verdict(row: dict[str, object], lock_on: str) -> tuple[str, str]:
    """Eligibility verdict and stable reason code for one registration."""
    if row["status"] != "approved":
        return "ineligible", f"registration_{row['status']}"
    if str(row["registered_on"]) > lock_on:
        return "locked_out", "registered_after_lock"
    eligible_from = row["eligible_from"]
    if eligible_from is not None and str(eligible_from) > lock_on:
        return "locked_out", "eligible_after_lock"
    eligible_until = row["eligible_until"]
    if eligible_until is not None and str(eligible_until) < lock_on:
        return "ineligible", "eligibility_expired_before_lock"
    return "eligible", "registered_before_lock"


def bracket_eligibility(repo: Repository, bracket_id: int, *, lock_on: str) -> dict[str, object]:
    """Per-team playoff eligibility at the roster lock date."""
    lock_date = parse_date(lock_on, field="lock_on").isoformat()
    eligibility_bracket, division = bracket_and_division(repo, bracket_id)
    team_ids = _bracket_team_ids(repo, bracket_id, int(division["id"]))
    teams = repo.get_many("team", team_ids)
    bracket_registrations = repo.store.query(
        "SELECT r.team_id, r.player_id, r.status, r.registered_on,"
        " r.eligible_from, r.eligible_until, p.full_name AS player" + REGISTRATION_PLAYER_JOIN +
        " WHERE r.season_id = ?"
        " AND " + json_in("r.team_id") +
        " ORDER BY r.team_id, p.full_name",
        (int(division["season_id"]), json_ids(team_ids)))
    by_team: dict[int, list[dict[str, object]]] = {
        team_id: [] for team_id in team_ids}
    for registration in bracket_registrations:
        verdict, reason = _verdict(registration, lock_date)
        by_team[int(registration["team_id"])].append({
            "player_id": registration["player_id"],
            "player": registration["player"],
            "registered_on": registration["registered_on"],
            "verdict": verdict, "reason": reason})
    roster_min = int(division["roster_min"])
    team_views: list[dict[str, object]] = []
    eligible_total = 0
    locked_out_total = 0
    for team_id in team_ids:
        players = by_team[team_id]
        eligible = [p for p in players if p["verdict"] == "eligible"]
        locked_out = [p for p in players if p["verdict"] == "locked_out"]
        eligible_total += len(eligible)
        locked_out_total += len(locked_out)
        team_views.append({
            "team_id": team_id, "team": teams[team_id]["name"],
            "eligible_count": len(eligible),
            "locked_out_count": len(locked_out),
            "ineligible_count": len(players) - len(eligible) - len(locked_out),
            "roster_min": roster_min,
            "meets_roster_min": len(eligible) >= roster_min,
            "players": players})
    below_min = [view["team"] for view in team_views
                 if not view["meets_roster_min"]]
    return {"bracket_id": bracket_id, "lock_on": lock_date,
            "bracket_status": eligibility_bracket["status"], "teams": team_views,
            "teams_below_roster_min": below_min,
            "total_eligible": eligible_total,
            "total_locked_out": locked_out_total}
