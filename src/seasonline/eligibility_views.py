"""Live eligibility views: age bands, windows, squads, transfers, audits.

Computed from stored rows at explicit dates; nothing here writes.
The pure engines in ``eligibility_rules``/``eligibility_windows`` own
the arithmetic, these adapters feed them stored values and render
verdicts with the dates an operator needs to act on them.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.domain_eligibility import (
    eligibility_findings,
    registration_window_dates,
)
from seasonline.eligibility_rules import AgeBand, check_age_band
from seasonline.eligibility_windows import (
    TransferRequest,
    transfer_verdict,
)
from seasonline.errors import require_input
from seasonline.repository import Repository
from seasonline.sql_shapes import (
    EVENT_FIXTURE_JOIN,
    FIXTURE_DIVISION_JOIN,
    REGISTRATION_PLAYER_NAME_JOIN,
    REGISTRATION_TEAM_JOIN,
    SUSPENSION_REGISTRATION_JOIN,
    active_suspension_clause,
)
from seasonline.timeutil import age_on, parse_date


def _turns_on(born: date, years: int) -> date:
    """Date a player turns ``years``; 29 Feb birthdays fall on 1 Mar
    in non-leap years, matching ``age_on`` exactly."""
    try:
        return date(born.year + years, born.month, born.day)
    except ValueError:
        return date(born.year + years, 3, 1)


def player_age_band(repo: Repository, player_id: int, *, team_id: int,
                    playing_up_years: int = 0) -> dict[str, object]:
    """Age-band verdict for a player against a team's division.

    Age is judged on the season start date.  Boundary dates are exact:
    turning ``min_age`` on the season start is in band, turning it the
    day after is a year short; turning ``max_age + 1`` on the season
    start is too old, the day after is still in band.  A division with
    only one bound judges that bound alone; with neither, the verdict
    is ``unbanded`` and no age judgement is invented.
    """
    require_input(0 <= playing_up_years <= 3, "invalid_playing_up",
                  f"years {playing_up_years}")
    player = repo.get("player", player_id)
    team, division, season = repo.team_context(team_id)
    born = parse_date(str(player["date_of_birth"]), field="date_of_birth")
    season_start = parse_date(str(season["starts_on"]), field="starts_on")
    age = age_on(born, season_start)
    category = None
    min_age = division["min_age"]
    max_age = division["max_age"]
    if min_age is not None and max_age is not None:
        verdict = check_age_band(born, AgeBand(int(min_age), int(max_age)),
                                 season_start, playing_up_years)
        category, eligible = verdict.category, verdict.eligible
        shortfall, excess = verdict.shortfall_years, verdict.excess_years
    elif min_age is not None and age < int(min_age):
        shortfall = int(min_age) - age
        category = "playing_up" if shortfall <= playing_up_years else "too_young"
        eligible, excess = category == "playing_up", 0
    elif max_age is not None and age > int(max_age):
        category, eligible, shortfall, excess = "too_old", False, 0, age - int(max_age)
    elif min_age is None and max_age is None:
        category, eligible, shortfall, excess = "unbanded", True, 0, 0
    if category is None:
        category, eligible, shortfall, excess = "in_band", True, 0, 0
    return {"player_id": player_id, "player": player["full_name"],
        "date_of_birth": born.isoformat(), "team_id": team_id,
        "team": team["name"], "division_id": division["id"],
        "division": division["name"], "season_id": season["id"],
        "season_starts_on": season_start.isoformat(),
        "age_at_season_start": age, "min_age": min_age, "max_age": max_age,
        "playing_up_years": playing_up_years, "category": category,
        "eligible": eligible, "shortfall_years": shortfall,
        "excess_years": excess,
        "turns_min_age_on": (_turns_on(born, int(min_age)).isoformat()
                             if min_age is not None else None),
        "last_in_band_day": ((_turns_on(born, int(max_age) + 1)
                              - timedelta(days=1)).isoformat()
                             if max_age is not None else None),
        "birthday_on_season_start": _turns_on(born, age) == season_start,
    }


def team_squad_readiness(repo: Repository, team_id: int, *, as_of: str,
                         squad_size: int = 18) -> dict[str, object]:
    """Matchday squad readiness: approved, available, shortfall, blockers.

    Availability excludes players suspended on ``as_of`` (batch-loaded,
    never one query per player).  ``ready`` needs at least the division
    roster minimum available, a full matchday squad of ``squad_size``
    and an available goalkeeper -- a squad of outfielders alone cannot
    start a match.  Each shortfall is a coded blocker with the exact
    numbers, and ``pending_can_fill_shortfall`` says whether promoting
    pending registrations alone would close the squad gap.
    """
    readiness_day = parse_date(as_of, field="as_of")
    require_input(1 <= squad_size <= 30, "squad_size_range",
                  f"squad size {squad_size} must be between 1 and 30")
    team, division, season = repo.team_context(team_id)
    squad_season_id = int(season["id"])
    approved = repo.store.query(
        "SELECT p.id AS player_id, p.full_name, p.position,"
        " r.shirt_number FROM registrations r"
        + REGISTRATION_PLAYER_NAME_JOIN +
        " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
        " ORDER BY p.full_name, p.id", (team_id, squad_season_id))
    suspended_ids = {int(row["player_id"]) for row in repo.store.query(
        "SELECT DISTINCT s.player_id FROM suspensions s"
        + SUSPENSION_REGISTRATION_JOIN +
        " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'"
        " AND " + active_suspension_clause("s"),
        (team_id, squad_season_id, readiness_day.isoformat(), readiness_day.isoformat()))}
    pending = repo.store.scalar_int(
        "SELECT COUNT(*) FROM registrations WHERE team_id = ?"
        " AND season_id = ? AND status = 'pending'", (team_id, squad_season_id))
    players = [{"player_id": row["player_id"], "player": row["full_name"],
                "position": row["position"], "shirt_number": row["shirt_number"],
                "suspended": int(row["player_id"]) in suspended_ids,
                "available": int(row["player_id"]) not in suspended_ids}
               for row in approved]
    available = sum(1 for player in players if player["available"])
    roster_min, roster_max = int(division["roster_min"]), int(division["roster_max"])
    blockers: list[dict[str, object]] = []
    if available < roster_min:
        blockers.append({"code": "below_roster_minimum",
                         "available": available, "required": roster_min})
    if available < squad_size:
        blockers.append({"code": "matchday_squad_short",
                         "available": available, "required": squad_size,
                         "shortfall": squad_size - available})
    if len(players) > roster_max:
        blockers.append({"code": "above_roster_maximum",
                         "approved": len(players), "maximum": roster_max})
    positions: dict[str, int] = {}
    for player in players:
        if player["available"]:
            label = str(player["position"] or "unspecified")
            positions[label] = positions.get(label, 0) + 1
    available_keepers = positions.get("goalkeeper", 0)
    if available_keepers == 0:
        blockers.append({"code": "no_available_goalkeeper",
                         "available_goalkeepers": 0, "required": 1})
    squad_shortfall = max(0, squad_size - available)
    return {"team_id": team_id, "team": team["name"], "season_id": squad_season_id,
            "as_of": as_of, "squad_size": squad_size,
            "roster_min": roster_min, "roster_max": roster_max,
            "approved": len(players), "pending": pending,
            "available": available, "suspended": len(suspended_ids),
            "places_left": roster_max - len(players),
            "available_positions": dict(sorted(positions.items())),
            "available_goalkeepers": available_keepers,
            "goalkeeper_cover": available_keepers > 0,
            "squad_shortfall": squad_shortfall,
            "pending_can_fill_shortfall": pending >= squad_shortfall > 0,
            "ready": not blockers, "blockers": blockers, "players": players}


def player_transfer_check(repo: Repository, player_id: int, *,
                          to_team_id: int, on: str,
                          clearance_certificate: bool = False
                          ) -> dict[str, object]:
    """Transfer verdict for a move to ``to_team_id`` on ``on``.

    The destination season's registration window is the transfer
    window (inclusive, no grace).  Cup-tied is a competition lock,
    not a league block: appearances (match events in distinct
    fixtures) for another team in the same season lock the player
    out of cup selection for the new club but never refuse the
    transfer itself.  Destination eligibility findings ride along,
    except ``already_registered`` -- the transfer is precisely the
    act that replaces that registration.
    """
    transfer_day = parse_date(on, field="on")
    transferring_player = repo.get("player", player_id)
    destination, division, season = repo.team_context(to_team_id)
    transfer_season_id = int(season["id"])
    current = repo.store.query_one(
        "SELECT r.team_id, t.name AS team_name FROM registrations r"
        + REGISTRATION_TEAM_JOIN + " WHERE r.player_id = ?"
        " AND r.status = 'approved' ORDER BY r.id DESC LIMIT 1", (player_id,))
    from_name = str(current["team_name"]) if current else ""
    completed = repo.store.scalar_int(
        "SELECT COUNT(*) FROM transfers WHERE player_id = ?"
        " AND season_id = ? AND status = 'completed'", (player_id, transfer_season_id))
    appearances = repo.store.query_one(
        "SELECT COUNT(DISTINCT CASE WHEN e.team_id != ? THEN e.fixture_id END)"
        " AS for_other,"
        " COUNT(DISTINCT CASE WHEN e.team_id = ? THEN e.fixture_id END)"
        " AS for_destination FROM match_events e"
        + EVENT_FIXTURE_JOIN
        + FIXTURE_DIVISION_JOIN +
        " WHERE e.player_id = ? AND d.season_id = ? AND e.status != 'void'",
        (to_team_id, to_team_id, player_id, transfer_season_id)) or {}
    for_other = int(appearances.get("for_other") or 0)
    verdict = transfer_verdict(
        TransferRequest(from_team=from_name, to_team=str(destination["name"]),
                        cup_appearances_for_other=for_other,
                        transfers_this_season=completed,
                        has_clearance_certificate=clearance_certificate),
        *registration_window_dates(season), transfer_day)
    findings = [finding for finding in eligibility_findings(
        repo, player_id=player_id, team_id=to_team_id, on=transfer_day)
        if finding["code"] != "already_registered"]
    reasons = [*verdict.reasons,
               *(str(finding["code"]) for finding in findings)]
    return {"player_id": player_id, "player": transferring_player["full_name"],
            "from_team": from_name or None, "to_team_id": to_team_id,
            "to_team": destination["name"], "division_id": division["id"],
            "season_id": transfer_season_id, "on": on, "window_phase": verdict.phase,
            "eligible": verdict.eligible and not findings,
            "cup_tied": verdict.cup_tied,
            "cup_appearances_for_other": for_other,
            "appearances_for_destination": int(
                appearances.get("for_destination") or 0),
            "transfers_this_season": completed,
            "clearance_certificate": clearance_certificate,
            "reasons": reasons, "findings": findings}
