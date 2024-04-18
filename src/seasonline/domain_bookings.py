"""Venue bookings: pitch reservations that cannot clash with fixtures.

A booking reserves one pitch for a time window (training, a cup final, a
community event).  Confirmation re-checks conflicts inside the transaction:
another confirmed booking on the same pitch, or a fixture whose match plus
turnaround window overlaps, refuses rather than double-letting the pitch.
Requested bookings hold nothing -- only confirmed ones block.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, collect_blockers, require_status
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    FIXTURE_DIVISION_JOIN,
    FIXTURE_TEAMS_JOIN,
    live_fixture_clause,
)
from seasonline.store import Row
from seasonline.timeutil import minutes_of, occupancy_window, overlaps, parse_date, parse_time


def _window(starts_at: str, ends_at: str) -> tuple[int, int]:
    start = minutes_of(parse_time(starts_at, field="starts_at"))
    end = minutes_of(parse_time(ends_at, field="ends_at"))
    if end <= start:
        raise InputError("booking_window", "booking must end after it starts")
    return start, end


def venue_gate_blockers(repo: Repository, venue_id: int, pitch: int,
                        start: int, end: int) -> list[str]:
    """Venue status, pitch existence and opening-window blockers."""
    venue = repo.find("venue", venue_id)
    if venue is None:
        return [f"venue {venue_id} does not exist"]
    opens = venue["opens_at"]
    closes = venue["closes_at"]
    return collect_blockers((
        (venue["status"] != "active", f"venue is {venue['status']}"),
        (pitch > int(venue["pitches"]),
         f"venue has {venue['pitches']} pitches, pitch {pitch} does not exist"),
        (bool(opens) and start < minutes_of(parse_time(str(opens))),
         f"kickoff before venue opens {opens}"),
        (bool(closes) and end > minutes_of(parse_time(str(closes))),
         f"window ends after venue closes {closes}"),))


def booking_conflicts(
    repo: Repository, *, venue_id: int, pitch: int, booked_on: str,
    starts_at: str, ends_at: str, exclude_booking_id: int | None = None, ) -> list[str]:
    """All reasons this pitch window is unavailable, empty when free."""
    parse_date(booked_on, field="booked_on")
    start, end = _window(starts_at, ends_at)
    booking_blockers = venue_gate_blockers(repo, venue_id, pitch, start, end)
    conflicting_bookings = repo.store.query(
        "SELECT id, starts_at, ends_at, purpose FROM venue_bookings"
        " WHERE venue_id = ? AND pitch = ? AND booked_on = ?"
        " AND status = 'confirmed' AND id != ? ORDER BY starts_at",
        (venue_id, pitch, booked_on, exclude_booking_id or -1),
    )
    for other in conflicting_bookings:
        other_start, other_end = _window(
            str(other["starts_at"]), str(other["ends_at"])
        )
        if overlaps(start, end, other_start, other_end):
            booking_blockers.append(
                f"pitch {pitch} booked {other['starts_at']}-{other['ends_at']}"
                f" for {other['purpose'] or 'an event'}"
            )
    fixtures = repo.store.query(
        "SELECT f.id, f.kickoff_at, d.match_minutes, d.turnaround_minutes,"
        " h.name AS home_team, a.name AS away_team FROM fixtures f"
        + FIXTURE_DIVISION_JOIN + FIXTURE_TEAMS_JOIN +
        " WHERE f.venue_id = ? AND f.pitch = ? AND f.scheduled_on = ?"
        " AND " + live_fixture_clause() +
        " ORDER BY f.kickoff_at",
        (venue_id, pitch, booked_on),
    )
    for booked_fixture in fixtures:
        kickoff, fixture_end = occupancy_window(
            str(booked_fixture["kickoff_at"]), int(booked_fixture["match_minutes"]),
            int(booked_fixture["turnaround_minutes"]))
        if overlaps(start, end, kickoff, fixture_end):
            booking_blockers.append(
                f"pitch {pitch} hosts {booked_fixture['home_team']} v"
                f" {booked_fixture['away_team']} at {booked_fixture['kickoff_at']}"
            )
    return booking_blockers


@atomic("request_booking")
def request_booking(
    repo: Repository, *, venue_id: int, booked_on: str, starts_at: str,
    ends_at: str, actor: str, at: str, pitch: int = 1, purpose: str = "",
    cost_cents: int = 0, fixture_id: int | None = None, ) -> Row:
    parse_date(booked_on, field="booked_on")
    _window(starts_at, ends_at)
    if cost_cents < 0:
        raise InputError("booking_cost", "booking cost must not be negative")
    requested_conflicts = booking_conflicts(
        repo, venue_id=venue_id, pitch=pitch, booked_on=booked_on,
        starts_at=starts_at, ends_at=ends_at,
    )
    if requested_conflicts:
        raise RefusalError("booking_conflict", "; ".join(requested_conflicts))
    return repo.create("venue-booking",
        { "venue_id": venue_id, "fixture_id": fixture_id,
            "booked_on": booked_on, "starts_at": starts_at,
            "ends_at": ends_at, "pitch": pitch,
            "purpose": purpose or None, "cost_cents": cost_cents,},
        actor=actor, at=at, status="requested",
    )


@atomic("confirm_booking")
def confirm_booking(repo: Repository, booking_id: int, *, actor: str, at: str) -> Row:
    """Confirm after re-checking: a fixture may have landed since request."""
    booking = repo.get("venue-booking", booking_id)
    require_status(booking, ("requested",), "booking_not_requested", "booking")
    confirm_conflicts = booking_conflicts(
        repo, venue_id=int(booking["venue_id"]),
        pitch=int(booking["pitch"]), booked_on=str(booking["booked_on"]),
        starts_at=str(booking["starts_at"]), ends_at=str(booking["ends_at"]),
        exclude_booking_id=booking_id,
    )
    if confirm_conflicts:
        raise RefusalError("booking_conflict", "; ".join(confirm_conflicts))
    return repo.domain_transition("venue-booking", booking_id, "confirmed", actor, at)


@atomic("cancel_booking", reason=True)
def cancel_booking(repo: Repository, booking_id: int, *, actor: str, at: str, reason: str) -> Row:
    booking = repo.get("venue-booking", booking_id)
    require_status(booking, ("requested", "confirmed"),
                   "booking_not_cancellable", "booking")
    return repo.domain_transition(
        "venue-booking", booking_id, "cancelled", actor, at, reason=reason)


def venue_availability(repo: Repository, venue_id: int, *, on: str,
                       kickoff_at: str, minutes: int = 120,
                       pitch: int = 1) -> dict[str, object]:
    """Whether a availability_venue_row pitch can host a fixture window, with blockers.

    Confirmed bookings and fixtures already placed are blackouts; availability_venue_row
    status and opening hours gate the window before either is consulted.
    """
    availability_day = parse_date(on, field="on").isoformat()
    ends_at = _plus_minutes(kickoff_at, minutes)
    start, end = _window(kickoff_at, ends_at)
    availability_venue_row = repo.get("venue", venue_id)
    blockers = venue_gate_blockers(repo, venue_id, pitch, start, end)
    blockers.extend(booking_conflicts(
        repo, venue_id=venue_id, pitch=pitch, booked_on=availability_day,
        starts_at=kickoff_at, ends_at=ends_at))
    unique = list(dict.fromkeys(blockers))
    return {"venue_id": venue_id, "venue": availability_venue_row["name"],
            "on": availability_day,
            "kickoff_at": kickoff_at, "minutes": minutes, "pitch": pitch,
            "available": not unique, "blockers": unique}


def _plus_minutes(clock: str, minutes: int) -> str:
    """Clock text ``minutes`` after ``clock``; refuses crossing midnight."""
    total = minutes_of(parse_time(clock, field="kickoff_at")) + minutes
    if minutes <= 0 or total >= 1440:
        raise InputError("availability_window",
                         "window must fit inside the day")
    return f"{total // 60:02d}:{total % 60:02d}"
