"""Fixture scheduling with conflict rules.

A fixture occupies its venue pitch and both teams for ``match_minutes`` plus
the division turnaround.  Scheduling refuses venue-pitch overlaps, team
overlaps, and breaches of the division rest-days rule between a team's
fixtures.  Round-robin generation uses the circle method and is a pure
function of the team list, so the pairing plan is testable without a database.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline import season_lifecycle as life
from seasonline.domain_bookings import venue_gate_blockers
from seasonline.domain_season import phase_gate_blocker
from seasonline.errors import RefusalError
from seasonline.fixture_constraints import (
    Blackout,
    TeamFixture,
    absolute_minutes,
    blackout_blockers,
    rest_blockers,
)
from seasonline.repository import Repository, atomic, json_ids
from seasonline.sql_shapes import (
    FIXTURE_DIVISION_JOIN,
    live_fixture_clause,
    team_fixture_clause,
)
from seasonline.store import Row
from seasonline.timeutil import (
    minutes_of,
    occupancy_window,
    overlaps,
    parse_date,
    parse_time,
)

LIVE_STATUSES = ("scheduled", "confirmed", "played", "forfeited")


def _venue_blockers(repo: Repository, venue_id: int, pitch: int,
                    scheduled_on: str, start: int, end: int) -> list[str]:
    """Shared venue gate plus confirmed-booking blackouts on the pitch."""
    found = venue_gate_blockers(repo, venue_id, pitch, start, end)
    venue_bookings = repo.store.query(
        "SELECT starts_at, ends_at, purpose FROM venue_bookings"
        " WHERE venue_id = ? AND pitch = ? AND booked_on = ?"
        " AND status = 'confirmed' ORDER BY starts_at",
        (venue_id, pitch, scheduled_on))
    venue_day = parse_date(scheduled_on, field="scheduled_on")
    blackouts = tuple(
        Blackout(venue_id, venue_day, minutes_of(parse_time(str(row["starts_at"]))),
                 minutes_of(parse_time(str(row["ends_at"]))),
                 str(row["purpose"] or "booked"))
        for row in venue_bookings)
    found.extend(blackout_blockers(venue_id, venue_day, start, end - start,
                                   blackouts))
    return found


def _rest_blockers(repo: Repository, division: Row, team_ids: tuple[int, int],
                   day: date, start: int, end: int,
                   exclude_fixture_id: int | None, min_rest_hours: int,
                   allow_double_header: bool) -> list[str]:
    """Same-day and rest-hours blockers from each side's nearby fixtures."""
    span = max(2, min_rest_hours // 24 + 2)
    rest_rows = repo.store.query(
        "SELECT f.id, f.scheduled_on, f.kickoff_at, f.home_team_id,"
        " f.away_team_id, d.match_minutes, d.turnaround_minutes"
        " FROM fixtures f" + FIXTURE_DIVISION_JOIN +
        " WHERE " + team_fixture_clause()
        + " AND " + live_fixture_clause(rest=True) +
        " AND (? IS NULL OR f.id != ?)"
        " AND f.scheduled_on BETWEEN ? AND ? ORDER BY f.scheduled_on, f.id",
        (json_ids(team_ids), json_ids(team_ids), exclude_fixture_id,
         exclude_fixture_id, (day - timedelta(days=span)).isoformat(),
         (day + timedelta(days=span)).isoformat()))
    rest_found: list[str] = []
    for side in dict.fromkeys(team_ids):
        candidate = TeamFixture(0, side, absolute_minutes(day, start),
                                absolute_minutes(day, end))
        existing = []
        for fixture_row in [row for row in rest_rows if side in (
                row["home_team_id"], row["away_team_id"])]:
            other_day = parse_date(str(fixture_row["scheduled_on"]))
            other_start = absolute_minutes(
                other_day, minutes_of(parse_time(str(fixture_row["kickoff_at"]))))
            occupancy = int(fixture_row["match_minutes"]) + int(fixture_row["turnaround_minutes"])
            existing.append(TeamFixture(int(fixture_row["id"]), side, other_start,
                                        other_start + occupancy))
        rest_found.extend(f"team {side}: {reason}" for reason in rest_blockers(
            candidate, existing, min_rest_hours=min_rest_hours,
            allow_double_header=allow_double_header))
    return rest_found


def _team_blockers(repo: Repository, division_id: int,
                   home_team_id: int, away_team_id: int) -> tuple[dict[int, Row], list[str]]:
    """Existence, division and status blockers for the two teams."""
    teams = repo.get_many("team", [home_team_id, away_team_id])
    team_issue_list: list[str] = []
    for team_id in dict.fromkeys((home_team_id, away_team_id)):
        team = teams.get(team_id)
        if team is None:
            team_issue_list.append(f"team {team_id} does not exist")
        if team is not None and int(team["division_id"]) != division_id:
            team_issue_list.append(f"{team['name']} is not in this division")
        if team is not None and team["status"] in ("withdrawn", "archived"):
            team_issue_list.append(f"{team['name']} is {team['status']}")
    return teams, team_issue_list


def _same_day_blockers(repo: Repository, *, teams: dict[int, Row],
                       home_team_id: int, away_team_id: int,
                       venue_id: int | None, pitch: int, scheduled_on: str,
                       start: int, end: int,
                       exclude_fixture_id: int | None) -> list[str]:
    """Pitch and team clashes with fixtures overlapping the window."""
    same_day = repo.store.query(
        "SELECT f.id, f.kickoff_at, f.venue_id, f.pitch, f.home_team_id, f.away_team_id,"
        " d.match_minutes, d.turnaround_minutes FROM fixtures f" + FIXTURE_DIVISION_JOIN +
        " WHERE f.scheduled_on = ? AND " + live_fixture_clause() +
        " AND (? IS NULL OR f.id != ?)",
        (scheduled_on, exclude_fixture_id, exclude_fixture_id),
    )
    same_day_issue_list: list[str] = []
    for other in same_day:
        same_day_start, same_day_end = occupancy_window(
            str(other["kickoff_at"]), int(other["match_minutes"]),
            int(other["turnaround_minutes"]))
        if overlaps(start, end, same_day_start, same_day_end) and \
                venue_id is not None and other["venue_id"] == venue_id \
                and other["pitch"] == pitch:
            same_day_issue_list.append(
                f"venue pitch {pitch} already booked by fixture {other['id']}")
        shared = ({home_team_id, away_team_id}
                  & {other["home_team_id"], other["away_team_id"]}
                  if overlaps(start, end, same_day_start, same_day_end) else set())
        for team_id in sorted(shared):
            name = teams[int(team_id)]["name"] if int(team_id) in teams else team_id
            same_day_issue_list.append(f"{name} already plays fixture {other['id']} at that time")
    return same_day_issue_list


def _rest_day_blockers(repo: Repository, *, division: Row,
                       teams: dict[int, Row], home_team_id: int,
                       away_team_id: int, scheduled_on: str, day: date,
                       exclude_fixture_id: int | None) -> list[str]:
    """Division rest-day blockers from nearby fixtures of either team."""
    rest = int(division["rest_days"])
    if not rest:
        return []
    nearby = repo.store.query(
        "SELECT id, scheduled_on, home_team_id, away_team_id FROM fixtures"
        " WHERE " + team_fixture_clause("")
        + " AND " + live_fixture_clause("", rest=True) +
        " AND scheduled_on != ? AND (? IS NULL OR id != ?)"
        " AND scheduled_on BETWEEN ? AND ? ORDER BY scheduled_on, id",
        (json_ids((home_team_id, away_team_id)),
         json_ids((home_team_id, away_team_id)),
         scheduled_on, exclude_fixture_id, exclude_fixture_id,
         (day - timedelta(days=rest)).isoformat(),
         (day + timedelta(days=rest)).isoformat()),
    )
    rest_day_issue_list: list[str] = []
    for other in nearby:
        gap = abs((parse_date(str(other["scheduled_on"])) - day).days)
        playing = ({int(other["home_team_id"]), int(other["away_team_id"])}
                   if gap <= rest else set())
        for team_id in dict.fromkeys((home_team_id, away_team_id)):
            if team_id in playing and team_id in teams:
                rest_day_issue_list.append(
                    f"{teams[team_id]['name']} plays fixture {other['id']}"
                    f" {gap} day(s) away; division needs {rest} rest day(s)")
    return rest_day_issue_list


def fixture_conflicts(
    repo: Repository, *, division_id: int, home_team_id: int, away_team_id: int,
    venue_id: int | None, pitch: int, scheduled_on: str, kickoff_at: str,
    exclude_fixture_id: int | None = None, min_rest_hours: int = 0,
    allow_double_header: bool = False, ) -> list[str]:
    """All scheduling fixture_blockers for a proposed fixture (empty = clear).

    The slot itself is validated here (real date, real kickoff), so
    schedule and reschedule inherit the refusal without repeating it.
    """
    conflict_division = repo.get("division", division_id)
    conflict_day = parse_date(scheduled_on, field="scheduled_on")
    start, end = occupancy_window(kickoff_at, int(conflict_division["match_minutes"]),
                                  int(conflict_division["turnaround_minutes"]))
    fixture_blockers: list[str] = []
    gate = phase_gate_blocker(repo, int(conflict_division["season_id"]),
                              life.SCHEDULING_PHASES)
    if gate is not None:
        fixture_blockers.append(gate)
    if home_team_id == away_team_id:
        fixture_blockers.append("a team cannot play itself")
    if venue_id is not None:
        fixture_blockers.extend(_venue_blockers(repo, venue_id, pitch, scheduled_on,
                                         start, end))
    teams, team_blockers = _team_blockers(repo, division_id,
                                          home_team_id, away_team_id)
    fixture_blockers.extend(team_blockers)
    fixture_blockers.extend(_same_day_blockers(
        repo, teams=teams, home_team_id=home_team_id, away_team_id=away_team_id,
        venue_id=venue_id, pitch=pitch, scheduled_on=scheduled_on,
        start=start, end=end, exclude_fixture_id=exclude_fixture_id))
    if min_rest_hours or not allow_double_header:
        fixture_blockers.extend(_rest_blockers(
            repo, conflict_division, (home_team_id, away_team_id), conflict_day, start, end,
            exclude_fixture_id, min_rest_hours, allow_double_header))
    fixture_blockers.extend(_rest_day_blockers(
        repo, division=conflict_division, teams=teams, home_team_id=home_team_id,
        away_team_id=away_team_id, scheduled_on=scheduled_on, day=conflict_day,
        exclude_fixture_id=exclude_fixture_id))
    return fixture_blockers

@atomic("schedule_fixture")
def schedule_fixture(
    repo: Repository, *, division_id: int, home_team_id: int, away_team_id: int,
    round_number: int, scheduled_on: str, kickoff_at: str, actor: str, at: str,
    venue_id: int | None = None, pitch: int = 1, min_rest_hours: int = 0,
    allow_double_header: bool = False, ) -> Row:
    schedule_conflicts = fixture_conflicts(
        repo, division_id=division_id, home_team_id=home_team_id,
        away_team_id=away_team_id, venue_id=venue_id, pitch=pitch,
        scheduled_on=scheduled_on, kickoff_at=kickoff_at,
        min_rest_hours=min_rest_hours,
        allow_double_header=allow_double_header,
    )
    if schedule_conflicts:
        raise RefusalError("fixture_conflict", "; ".join(schedule_conflicts))
    return repo.create("fixture",
        { "division_id": division_id, "home_team_id": home_team_id,
            "away_team_id": away_team_id, "venue_id": venue_id,
            "round_number": round_number, "scheduled_on": scheduled_on,
            "kickoff_at": kickoff_at, "pitch": pitch,},
        actor=actor, at=at, status="scheduled",
    )


@atomic("postpone_fixture", reason=True)
def postpone_fixture(repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str) -> Row:
    fixture = repo.fixture_in_status(fixture_id, ("scheduled", "confirmed"),
                                     "fixture_not_postponable")
    repo.update("fixture", fixture_id,
                {"postponed_reason": reason,
                 "originally_on": fixture["originally_on"] or fixture["scheduled_on"]},
                actor=actor, at=at)
    return repo.domain_transition("fixture", fixture_id, "postponed", actor, at, reason=reason)


@atomic("reschedule_fixture")
def reschedule_fixture(
    repo: Repository, fixture_id: int, *, scheduled_on: str, kickoff_at: str,
    actor: str, at: str, venue_id: int | None = None, pitch: int | None = None,
    min_rest_hours: int = 0, allow_double_header: bool = False, ) -> Row:
    moved_fixture = repo.fixture_in_status(
        fixture_id, ("scheduled", "confirmed", "postponed"),
        "fixture_not_reschedulable")
    new_venue = venue_id if venue_id is not None else moved_fixture["venue_id"]
    new_pitch = pitch if pitch is not None else int(moved_fixture["pitch"])
    reschedule_conflicts = fixture_conflicts(
        repo, division_id=int(moved_fixture["division_id"]),
        home_team_id=int(moved_fixture["home_team_id"]),
        away_team_id=int(moved_fixture["away_team_id"]),
        venue_id=new_venue, pitch=new_pitch, scheduled_on=scheduled_on,
        kickoff_at=kickoff_at, exclude_fixture_id=fixture_id,
        min_rest_hours=min_rest_hours,
        allow_double_header=allow_double_header,
    )
    reschedule_conflicts.extend(_official_move_blockers(
        repo, moved_fixture, scheduled_on, kickoff_at))
    if reschedule_conflicts:
        raise RefusalError("fixture_conflict", "; ".join(reschedule_conflicts))
    repo.update("fixture", fixture_id,
                {"scheduled_on": scheduled_on, "kickoff_at": kickoff_at,
                 "venue_id": new_venue, "pitch": new_pitch}, actor=actor, at=at)
    if moved_fixture["status"] == "postponed":
        return repo.domain_transition("fixture", fixture_id, "scheduled", actor, at)
    return repo.get("fixture", fixture_id)


@atomic("cancel_fixture", reason=True)
def cancel_fixture(repo: Repository, fixture_id: int, *, actor: str, at: str, reason: str) -> Row:
    return repo.transition_from(
        "fixture", fixture_id,
        ("scheduled", "confirmed", "postponed", "abandoned"),
        "fixture_not_cancellable", "cancelled", actor, at, reason=reason)

# The read-only move preview lives in scheduling_reschedule;
# re-exported here so scheduling callers keep one import home.
from seasonline.scheduling_reschedule import (  # noqa: E402
    official_move_blockers as _official_move_blockers,
)
from seasonline.scheduling_reschedule import reschedule_plan  # noqa: E402,F401
