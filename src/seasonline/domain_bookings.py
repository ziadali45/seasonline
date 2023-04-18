"""Venue bookings: pitch reservations that cannot clash with fixtures.

A booking reserves one pitch for a time window (training, a cup final, a
community event).  Confirmation re-checks conflicts inside the transaction:
another confirmed booking on the same pitch, or a fixture whose match plus
turnaround window overlaps, refuses rather than double-letting the pitch.
Requested bookings hold nothing -- only confirmed ones block.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import minutes_of, overlaps, parse_date, parse_time


def _window(starts_at: str, ends_at: str) -> tuple[int, int]:
    start = minutes_of(parse_time(starts_at, field="starts_at"))
    end = minutes_of(parse_time(ends_at, field="ends_at"))
    if end <= start:
        raise InputError("booking_window", "booking must end after it starts")
    return start, end


def booking_conflicts(
    repo: Repository, *, venue_id: int, pitch: int, booked_on: str,
    starts_at: str, ends_at: str, exclude_booking_id: int | None = None,
) -> list[str]:
    """All reasons this pitch window is unavailable, empty when free."""
    parse_date(booked_on, field="booked_on")
    start, end = _window(starts_at, ends_at)
    venue = repo.get("venue", venue_id)
    conflicts: list[str] = []
    if pitch > int(venue["pitches"]):
        conflicts.append(
            f"venue has {venue['pitches']} pitches, pitch {pitch} does not exist"
        )
    bookings = repo.store.query(
        "SELECT id, starts_at, ends_at, purpose FROM venue_bookings"
        " WHERE venue_id = ? AND pitch = ? AND booked_on = ?"
        " AND status = 'confirmed' AND id != ? ORDER BY starts_at",
        (venue_id, pitch, booked_on, exclude_booking_id or -1),
    )
    for other in bookings:
        other_start, other_end = _window(
            str(other["starts_at"]), str(other["ends_at"])
        )
        if overlaps(start, end, other_start, other_end):
            conflicts.append(
                f"pitch {pitch} booked {other['starts_at']}-{other['ends_at']}"
                f" for {other['purpose'] or 'an event'}"
            )
    fixtures = repo.store.query(
        "SELECT f.id, f.kickoff_at, d.match_minutes, d.turnaround_minutes,"
        " h.name AS home_team, a.name AS away_team FROM fixtures f"
        " JOIN divisions d ON d.id = f.division_id"
        " JOIN teams h ON h.id = f.home_team_id"
        " JOIN teams a ON a.id = f.away_team_id"
        " WHERE f.venue_id = ? AND f.pitch = ? AND f.scheduled_on = ?"
        " AND f.status IN ('scheduled','confirmed','played')"
        " ORDER BY f.kickoff_at",
        (venue_id, pitch, booked_on),
    )
    for fixture in fixtures:
        kickoff = minutes_of(parse_time(str(fixture["kickoff_at"])))
        fixture_end = kickoff + int(fixture["match_minutes"]) \
            + int(fixture["turnaround_minutes"])
        if overlaps(start, end, kickoff, fixture_end):
            conflicts.append(
                f"pitch {pitch} hosts {fixture['home_team']} v"
                f" {fixture['away_team']} at {fixture['kickoff_at']}"
            )
    return conflicts


def request_booking(
    repo: Repository, *, venue_id: int, booked_on: str, starts_at: str,
    ends_at: str, actor: str, at: str, pitch: int = 1, purpose: str = "",
    cost_cents: int = 0, fixture_id: int | None = None,
) -> Row:
    parse_date(booked_on, field="booked_on")
    _window(starts_at, ends_at)
    if cost_cents < 0:
        raise InputError("booking_cost", "booking cost must not be negative")
    with repo.store.transaction():
        conflicts = booking_conflicts(
            repo, venue_id=venue_id, pitch=pitch, booked_on=booked_on,
            starts_at=starts_at, ends_at=ends_at,
        )
        if conflicts:
            raise RefusalError("booking_conflict", "; ".join(conflicts))
        return repo.create(
            "venue-booking",
            {
                "venue_id": venue_id, "fixture_id": fixture_id,
                "booked_on": booked_on, "starts_at": starts_at,
                "ends_at": ends_at, "pitch": pitch,
                "purpose": purpose or None, "cost_cents": cost_cents,
            },
            actor=actor, at=at, status="requested",
        )


def confirm_booking(
    repo: Repository, booking_id: int, *, actor: str, at: str
) -> Row:
    """Confirm after re-checking: a fixture may have landed since request."""
    with repo.store.transaction():
        booking = repo.get("venue-booking", booking_id)
        if booking["status"] != "requested":
            raise RefusalError(
                "booking_not_requested", f"booking is {booking['status']}"
            )
        conflicts = booking_conflicts(
            repo, venue_id=int(booking["venue_id"]),
            pitch=int(booking["pitch"]), booked_on=str(booking["booked_on"]),
            starts_at=str(booking["starts_at"]), ends_at=str(booking["ends_at"]),
            exclude_booking_id=booking_id,
        )
        if conflicts:
            raise RefusalError("booking_conflict", "; ".join(conflicts))
        return repo.transition("venue-booking", booking_id, "confirmed",
                               actor=actor, at=at, domain=True)


def cancel_booking(
    repo: Repository, booking_id: int, *, actor: str, at: str, reason: str
) -> Row:
    require_reason(reason)
    with repo.store.transaction():
        booking = repo.get("venue-booking", booking_id)
        if booking["status"] not in ("requested", "confirmed"):
            raise RefusalError(
                "booking_not_cancellable", f"booking is {booking['status']}"
            )
        return repo.transition("venue-booking", booking_id, "cancelled",
                               actor=actor, at=at, reason=reason, domain=True)
