"""Fixture reschedule preview: blockers, knock-ons and audience.

Split from ``domain_scheduling``: the mutating schedule/postpone/
reschedule/cancel verbs stay there, while the read-only move
preview -- appointed officials rechecked against the new slot,
cascade knock-ons, and who must be notified -- lives here.
Nothing is written; the plan is what an operator reviews before
running the real reschedule, and ``domain_scheduling`` re-exports
``reschedule_plan`` for its existing callers.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.fixture_constraints import CascadeFixture, reschedule_cascade
from seasonline.repository import Repository, json_ids
from seasonline.sql_shapes import assignment_fixture_join
from seasonline.store import Row
from seasonline.timeutil import minutes_of, occupancy_window, overlaps, parse_date, parse_time


def official_move_blockers(repo: Repository, fixture: Row, scheduled_on: str,
                            kickoff_at: str) -> list[str]:
    """Appointed officials rechecked against the fixture's new slot.

    An official who would overlap another appointment that day, or pass
    the daily cap of two, blocks the move instead of being silently
    double-booked by it.
    """
    division = repo.get("division", int(fixture["division_id"]))
    start, end = occupancy_window(kickoff_at, int(division["match_minutes"]),
                                  int(division["turnaround_minutes"]))
    move_day = parse_date(scheduled_on, field="scheduled_on")
    # Neighbouring days included: occupancy crosses midnight both
    # ways, while the daily cap still counts only the move day.
    move_rows = repo.store.query(
        "SELECT a.official_id, f.id AS other_id, f.scheduled_on, f.kickoff_at,"
        " d.match_minutes, d.turnaround_minutes"
        + assignment_fixture_join(
            "f.scheduled_on BETWEEN ? AND ? AND f.id != ?") +
        " AND a.status IN ('offered','confirmed')"
        " AND a.official_id IN (SELECT official_id FROM official_assignments"
        "   WHERE fixture_id = ? AND status IN ('offered','confirmed'))"
        " ORDER BY a.official_id, f.scheduled_on, f.kickoff_at",
        ((move_day - timedelta(days=1)).isoformat(),
         (move_day + timedelta(days=1)).isoformat(),
         int(fixture["id"]), int(fixture["id"])))
    move_found: list[str] = []
    per_official: dict[int, int] = {}
    for official_row in move_rows:
        official_id = int(official_row["official_id"])
        if str(official_row["scheduled_on"]) == scheduled_on:
            per_official[official_id] = per_official.get(official_id, 0) + 1
        move_start, move_end = occupancy_window(
            str(official_row["kickoff_at"]), int(official_row["match_minutes"]),
            int(official_row["turnaround_minutes"]))
        offset = (parse_date(str(official_row["scheduled_on"])) - move_day).days * 1440
        move_start += offset
        move_end += offset
        if overlaps(start, end, move_start, move_end):
            move_found.append(
                f"official_covers_fixture:{official_id}:{official_row['other_id']}")
    for official_id, held in sorted(per_official.items()):
        if held >= 2:
            move_found.append(f"official_daily_cap:{official_id}:{held}/2")
    return move_found


def reschedule_plan(repo: Repository, fixture_id: int, *, scheduled_on: str,
                    kickoff_at: str, venue_id: int | None = None,
                    pitch: int | None = None,
                    min_rest_hours: int = 0) -> dict[str, object]:
    """Preview a planned_fixture move: blockers, downstream fixtures, audience.

    Nothing is written; the plan is the audited output an operator
    reviews before running ``planned_fixture reschedule`` for real.
    """
    planned_fixture, reschedule_division = repo.fixture_and_division(fixture_id)
    new_venue = venue_id if venue_id is not None else planned_fixture["venue_id"]
    new_pitch = pitch if pitch is not None else int(planned_fixture["pitch"])
    calendar_rows = repo.list_rows(
        "fixture", filters={"division_id": int(planned_fixture["division_id"])},
        order_by="scheduled_on")
    live = [row for row in calendar_rows
            if row["status"] in ("scheduled", "confirmed", "postponed")]
    assignments = repo.store.query(
        "SELECT fixture_id, official_id FROM official_assignments"
        " WHERE status IN ('offered','confirmed')"
        " AND fixture_id IN (SELECT value FROM json_each(?))"
        " ORDER BY fixture_id, official_id",
        (json_ids([int(row["id"]) for row in live]),))
    officials: dict[int, list[int]] = {}
    for assignment in assignments:
        officials.setdefault(int(assignment["fixture_id"]), []).append(
            int(assignment["official_id"]))
    calendar = tuple(
        CascadeFixture(int(row["id"]), int(row["home_team_id"]),
                       int(row["away_team_id"]), row["venue_id"],
                       int(row["pitch"]),
                       parse_date(str(row["scheduled_on"])),
                       minutes_of(parse_time(str(row["kickoff_at"]))),
                       tuple(officials.get(int(row["id"]), ())))
        for row in live)
    moving = next(row for row in calendar if row.fixture_id == fixture_id)
    duration = (int(reschedule_division["match_minutes"])
                + int(reschedule_division["turnaround_minutes"]))
    plan = reschedule_cascade(
        moving, new_day=parse_date(scheduled_on, field="scheduled_on"),
        new_kickoff_minutes=minutes_of(parse_time(kickoff_at)),
        new_venue_id=new_venue, new_pitch=new_pitch, calendar=calendar,
        duration_minutes=duration, min_rest_hours=min_rest_hours)
    from seasonline.domain_scheduling import fixture_conflicts

    conflicts = fixture_conflicts(
        repo, division_id=int(planned_fixture["division_id"]),
        home_team_id=int(planned_fixture["home_team_id"]),
        away_team_id=int(planned_fixture["away_team_id"]), venue_id=new_venue,
        pitch=new_pitch, scheduled_on=scheduled_on, kickoff_at=kickoff_at,
        exclude_fixture_id=fixture_id, min_rest_hours=min_rest_hours)
    conflicts.extend(official_move_blockers(repo, planned_fixture, scheduled_on,
                                             kickoff_at))
    return {"fixture_id": fixture_id, "scheduled_on": scheduled_on,
            "kickoff_at": kickoff_at, "venue_id": new_venue,
            "pitch": new_pitch, "feasible": not conflicts,
            "blockers": sorted(set(conflicts) | set(plan.blockers)),
            "affected": [{"fixture_id": affected_id,
                          "reasons": list(reasons)}
                         for affected_id, reasons in plan.affected],
            "notify_team_ids": list(plan.notify_team_ids),
            "notify_official_ids": list(plan.notify_official_ids),
            "notify_venue_ids": list(plan.notify_venue_ids)}
