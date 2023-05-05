"""Fixture scheduling with conflict rules.

A fixture occupies its venue pitch and both teams for ``match_minutes`` plus
the division turnaround.  Scheduling refuses venue-pitch overlaps, team
overlaps, and breaches of the division rest-days rule between a team's
fixtures.  Round-robin generation uses the circle method and is a pure
function of the team list, so the pairing plan is testable without a database.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import minutes_of, overlaps, parse_date, parse_time

LIVE_STATUSES = ("scheduled", "confirmed", "played", "forfeited")


def round_robin_rounds(team_ids: list[int], *, double: bool = False) -> list[list[tuple[int, int]]]:
    """Circle-method rounds; odd counts get a bye (paired with 0, dropped).

    Home/away alternates by round parity so no team is home every week.
    With ``double=True`` the mirror rounds follow with venues swapped.
    """
    teams = list(team_ids)
    if len(teams) < 2:
        raise InputError("round_robin_teams", "at least two teams are required")
    if len(set(teams)) != len(teams):
        raise InputError("round_robin_teams", "team ids must be unique")
    if len(teams) % 2:
        teams.append(0)
    count = len(teams)
    rounds: list[list[tuple[int, int]]] = []
    ring = teams[:]
    for round_index in range(count - 1):
        pairs: list[tuple[int, int]] = []
        for i in range(count // 2):
            home, away = ring[i], ring[count - 1 - i]
            if round_index % 2:
                home, away = away, home
            if home and away:
                pairs.append((home, away))
        rounds.append(pairs)
        ring = [ring[0], ring[-1], *ring[1:-1]]
    if double:
        rounds.extend([[(away, home) for home, away in pairs] for pairs in list(rounds)])
    return rounds


def _team_ids_json(home_team_id: int, away_team_id: int) -> str:
    return f"[{home_team_id}, {away_team_id}]"


def _window(division: Row, kickoff: str) -> tuple[int, int]:
    start = minutes_of(parse_time(kickoff, field="kickoff_at"))
    length = int(division["match_minutes"]) + int(division["turnaround_minutes"])
    return start, start + length


def fixture_conflicts(
    repo: Repository, *, division_id: int, home_team_id: int, away_team_id: int,
    venue_id: int | None, pitch: int, scheduled_on: str, kickoff_at: str,
    exclude_fixture_id: int | None = None,
) -> list[str]:
    """All scheduling conflicts for a proposed fixture (empty = clear)."""
    division = repo.get("division", division_id)
    day = parse_date(scheduled_on, field="scheduled_on")
    start, end = _window(division, kickoff_at)
    conflicts: list[str] = []
    if home_team_id == away_team_id:
        conflicts.append("a team cannot play itself")
    teams = repo.get_many("team", [home_team_id, away_team_id])
    for team_id in dict.fromkeys((home_team_id, away_team_id)):
        team = teams.get(team_id)
        if team is None:
            conflicts.append(f"team {team_id} does not exist")
            continue
        if int(team["division_id"]) != division_id:
            conflicts.append(f"{team['name']} is not in this division")
        if team["status"] in ("withdrawn", "archived"):
            conflicts.append(f"{team['name']} is {team['status']}")
    same_day = repo.store.query(
        "SELECT f.id, f.kickoff_at, f.venue_id, f.pitch, f.home_team_id, f.away_team_id,"
        " d.match_minutes, d.turnaround_minutes FROM fixtures f"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE f.scheduled_on = ? AND f.status IN ('scheduled','confirmed','played')"
        " AND (? IS NULL OR f.id != ?)",
        (scheduled_on, exclude_fixture_id, exclude_fixture_id),
    )
    for other in same_day:
        other_start = minutes_of(parse_time(str(other["kickoff_at"])))
        other_end = other_start + int(other["match_minutes"]) + int(other["turnaround_minutes"])
        if not overlaps(start, end, other_start, other_end):
            continue
        if venue_id is not None and other["venue_id"] == venue_id and other["pitch"] == pitch:
            conflicts.append(f"venue pitch {pitch} already booked by fixture {other['id']}")
        shared = {home_team_id, away_team_id} & {other["home_team_id"], other["away_team_id"]}
        for team_id in sorted(shared):
            name = teams[int(team_id)]["name"] if int(team_id) in teams else team_id
            conflicts.append(f"{name} already plays fixture {other['id']} at that time")
    rest = int(division["rest_days"])
    if rest:
        nearby = repo.store.query(
            "SELECT id, scheduled_on, home_team_id, away_team_id FROM fixtures"
            " WHERE (home_team_id IN (SELECT value FROM json_each(?))"
            "        OR away_team_id IN (SELECT value FROM json_each(?)))"
            " AND status IN ('scheduled','confirmed','played','forfeited')"
            " AND scheduled_on != ? AND (? IS NULL OR id != ?)"
            " AND scheduled_on BETWEEN ? AND ? ORDER BY scheduled_on, id",
            (_team_ids_json(home_team_id, away_team_id),
             _team_ids_json(home_team_id, away_team_id),
             scheduled_on, exclude_fixture_id, exclude_fixture_id,
             (day - timedelta(days=rest)).isoformat(),
             (day + timedelta(days=rest)).isoformat()),
        )
        for other in nearby:
            gap = abs((parse_date(str(other["scheduled_on"])) - day).days)
            if gap > rest:
                continue
            playing = {int(other["home_team_id"]), int(other["away_team_id"])}
            for team_id in dict.fromkeys((home_team_id, away_team_id)):
                if team_id in playing and team_id in teams:
                    conflicts.append(
                        f"{teams[team_id]['name']} plays fixture {other['id']}"
                        f" {gap} day(s) away; division needs {rest} rest day(s)"
                    )
    return conflicts


def schedule_fixture(
    repo: Repository, *, division_id: int, home_team_id: int, away_team_id: int,
    round_number: int, scheduled_on: str, kickoff_at: str, actor: str, at: str,
    venue_id: int | None = None, pitch: int = 1,
) -> Row:
    parse_date(scheduled_on, field="scheduled_on")
    parse_time(kickoff_at, field="kickoff_at")
    with repo.store.transaction():
        conflicts = fixture_conflicts(
            repo, division_id=division_id, home_team_id=home_team_id,
            away_team_id=away_team_id, venue_id=venue_id, pitch=pitch,
            scheduled_on=scheduled_on, kickoff_at=kickoff_at,
        )
        if conflicts:
            raise RefusalError("fixture_conflict", "; ".join(conflicts))
        return repo.create(
            "fixture",
            {
                "division_id": division_id, "home_team_id": home_team_id,
                "away_team_id": away_team_id, "venue_id": venue_id,
                "round_number": round_number, "scheduled_on": scheduled_on,
                "kickoff_at": kickoff_at, "pitch": pitch,
            },
            actor=actor, at=at, status="scheduled",
        )


def generate_round_robin(
    repo: Repository, *, division_id: int, first_round_on: str, kickoff_at: str,
    actor: str, at: str, double: bool = False, venue_id: int | None = None,
    round_gap_days: int = 7,
) -> list[Row]:
    """Create a full round-robin for active teams; all-or-nothing.

    Every fixture is conflict-checked inside one transaction, so a clash in
    round 9 rolls back rounds 1-8 instead of leaving a half-built calendar.
    """
    if round_gap_days < 1:
        raise InputError("round_gap", "round gap must be at least one day")
    first = parse_date(first_round_on, field="first_round_on")
    teams = repo.list_rows("team", status="active",
                           filters={"division_id": division_id}, order_by="name")
    if len(teams) < 2:
        raise RefusalError("round_robin_teams", "division needs at least two active teams")
    rounds = round_robin_rounds([int(team["id"]) for team in teams], double=double)
    created: list[Row] = []
    with repo.store.transaction():
        for index, pairs in enumerate(rounds):
            day = first + timedelta(days=index * round_gap_days)
            for pitch, (home, away) in enumerate(pairs, start=1):
                created.append(schedule_fixture(
                    repo, division_id=division_id, home_team_id=home, away_team_id=away,
                    round_number=index + 1, scheduled_on=day.isoformat(),
                    kickoff_at=kickoff_at, actor=actor, at=at,
                    venue_id=venue_id, pitch=pitch if venue_id else 1,
                ))
    return created


def postpone_fixture(
    repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed"):
            raise RefusalError("fixture_not_postponable",
                               f"fixture is {fixture['status']}")
        repo.update("fixture", fixture_id,
                    {"postponed_reason": reason,
                     "originally_on": fixture["originally_on"] or fixture["scheduled_on"]},
                    actor=actor, at=at)
        return repo.transition("fixture", fixture_id, "postponed",
                               actor=actor, at=at, reason=reason, domain=True)


def reschedule_fixture(
    repo: Repository, fixture_id: int, *, scheduled_on: str, kickoff_at: str,
    actor: str, at: str, venue_id: int | None = None, pitch: int | None = None,
) -> Row:
    parse_date(scheduled_on, field="scheduled_on")
    parse_time(kickoff_at, field="kickoff_at")
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] not in ("scheduled", "confirmed", "postponed"):
            raise RefusalError("fixture_not_reschedulable",
                               f"fixture is {fixture['status']}")
        new_venue = venue_id if venue_id is not None else fixture["venue_id"]
        new_pitch = pitch if pitch is not None else int(fixture["pitch"])
        conflicts = fixture_conflicts(
            repo, division_id=int(fixture["division_id"]),
            home_team_id=int(fixture["home_team_id"]),
            away_team_id=int(fixture["away_team_id"]),
            venue_id=new_venue, pitch=new_pitch, scheduled_on=scheduled_on,
            kickoff_at=kickoff_at, exclude_fixture_id=fixture_id,
        )
        if conflicts:
            raise RefusalError("fixture_conflict", "; ".join(conflicts))
        repo.update("fixture", fixture_id,
                    {"scheduled_on": scheduled_on, "kickoff_at": kickoff_at,
                     "venue_id": new_venue, "pitch": new_pitch},
                    actor=actor, at=at)
        if fixture["status"] == "postponed":
            return repo.transition("fixture", fixture_id, "scheduled",
                                   actor=actor, at=at, domain=True)
        return repo.get("fixture", fixture_id)


def cancel_fixture(
    repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        fixture = repo.get("fixture", fixture_id)
        if fixture["status"] in ("played", "forfeited", "cancelled"):
            raise RefusalError("fixture_not_cancellable", f"fixture is {fixture['status']}")
        return repo.transition("fixture", fixture_id, "cancelled",
                               actor=actor, at=at, reason=reason, domain=True)
