"""Scheduling follow-through: venue sharing, travel, postponements.

The calendar exists; this module judges what happens when venues are
shared between divisions, officials travel between appointments, and
a postponement knocks on into rest, pitches and people.  Pure values
in, exact verdicts out -- the domain adapter gathers stored rows and
only writes when a plan is applied.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import require_input, require_positive
from seasonline.timeutil import minutes_of, parse_time
from seasonline.verdicts import BlockerVerdict


class DayFixture(NamedTuple):
    """One fixture wanting a pitch on the shared day."""

    fixture_id: int
    division_id: int
    kickoff_at: str
    duration_minutes: int
    pitch: int | None = None


class BookingWindow(NamedTuple):
    """A non-fixture booking already holding one pitch."""

    pitch: int
    starts_at: str
    ends_at: str
    label: str


class PitchAssignment(NamedTuple):
    """Where one fixture landed, or why it could not."""

    fixture_id: int
    pitch: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class VenueSharingPlan(BlockerVerdict):
    """Greedy pitch plan for one venue day across divisions."""

    assignments: tuple[PitchAssignment, ...]
    pitch_minutes: tuple[tuple[int, int], ...]
    divisions_sharing: tuple[int, ...]
    unplaced_fixture_ids: tuple[int, ...]


def assess_venue_sharing(
        *, pitches: int, fixtures: Iterable[DayFixture],
        bookings: Iterable[BookingWindow],
        turnaround_minutes: int) -> VenueSharingPlan:
    """Place one day's fixtures onto a venue's pitches.

    Fixtures already carrying a pitch keep it and block that pitch
    for their window plus turnaround; the rest go greedily by
    kickoff onto the least-used pitch free for the whole window.
    A fixture no pitch can hold is reported unplaced with its
    reason rather than squeezed in -- sharing a venue never means
    double-booking it quietly.
    """
    require_positive(pitches, "venue_pitches",
                     f"pitches must be positive, got {pitches}")
    require_input(turnaround_minutes >= 0, "turnaround_minutes",
                  "turnaround must not be negative")
    busy: dict[int, list[tuple[int, int]]] = {
        pitch_number: [] for pitch_number in range(1, pitches + 1)}
    for booking in bookings:
        require_input(1 <= booking.pitch <= pitches, "booking_pitch",
                      f"booking pitch {booking.pitch} outside 1..{pitches}")
        busy[booking.pitch].append((
            minutes_of(parse_time(booking.starts_at, field="starts_at")),
            minutes_of(parse_time(booking.ends_at, field="ends_at"))))
    ordered_fixtures = sorted(
        fixtures, key=lambda row: (row.kickoff_at, row.fixture_id))
    plan_assignments: list[PitchAssignment] = []
    used_minutes: dict[int, int] = {pitch_number: 0 for pitch_number in busy}
    sharing_divisions: set[int] = set()
    unplaced: list[int] = []
    sharing_blockers: list[str] = []

    def reject_fixture(day_fixture: DayFixture, reason: str) -> None:
        plan_assignments.append(PitchAssignment(
            day_fixture.fixture_id, None, reason))
        unplaced.append(day_fixture.fixture_id)
        sharing_blockers.append(f"{reason}:{day_fixture.fixture_id}")

    def pitch_free(pitch_number: int, start: int, end: int) -> bool:
        return all(end + turnaround_minutes <= busy_start
                   or busy_end + turnaround_minutes <= start
                   for busy_start, busy_end in busy[pitch_number])

    for day_fixture in ordered_fixtures:
        require_positive(day_fixture.duration_minutes, "fixture_duration",
                         "fixture duration must be positive")
        kickoff = minutes_of(parse_time(day_fixture.kickoff_at,
                                        field="kickoff_at"))
        window_end = kickoff + day_fixture.duration_minutes
        if day_fixture.pitch is not None:
            chosen_pitch = day_fixture.pitch
            if not 1 <= chosen_pitch <= pitches:
                reject_fixture(day_fixture, "pitch_out_of_range")
                continue
            if not pitch_free(chosen_pitch, kickoff, window_end):
                reject_fixture(day_fixture, "pitch_conflict")
                continue
            placement_reason = "already_assigned"
        else:
            free_pitches = [pitch_number for pitch_number in busy
                            if pitch_free(pitch_number, kickoff, window_end)]
            if not free_pitches:
                reject_fixture(day_fixture, "no_pitch_free")
                continue
            chosen_pitch = min(free_pitches,
                               key=lambda number: (used_minutes[number], number))
            placement_reason = "placed"
        busy[chosen_pitch].append((kickoff, window_end))
        used_minutes[chosen_pitch] += day_fixture.duration_minutes
        sharing_divisions.add(day_fixture.division_id)
        plan_assignments.append(PitchAssignment(
            day_fixture.fixture_id, chosen_pitch, placement_reason))
    return VenueSharingPlan(
        assignments=tuple(plan_assignments),
        pitch_minutes=tuple(sorted(used_minutes.items())),
        divisions_sharing=tuple(sorted(sharing_divisions)),
        unplaced_fixture_ids=tuple(unplaced),
        blockers=tuple(sharing_blockers))
