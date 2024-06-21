"""Fixture scheduling with conflict rules.

A fixture occupies its venue pitch and both teams for ``match_minutes`` plus
the division turnaround.  Scheduling refuses venue-pitch overlaps, team
overlaps, and breaches of the division rest-days rule between a team's
fixtures.  Round-robin generation uses the circle method and is a pure
function of the team list, so the pairing plan is testable without a database.
"""

from __future__ import annotations

from seasonline import season_lifecycle as life
from seasonline.domain_season import phase_gate_blocker
from seasonline.errors import RefusalError
from seasonline.repository import Repository, atomic
from seasonline.scheduling_blockers import (
    LIVE_STATUSES,
    _rest_blockers,
    _rest_day_blockers,
    _same_day_blockers,
    _team_blockers,
    _venue_blockers,
)
from seasonline.store import Row
from seasonline.timeutil import (
    occupancy_window,
    parse_date,
)

__all__ = ["LIVE_STATUSES"]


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
