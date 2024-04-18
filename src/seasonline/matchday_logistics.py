"""Pitch utilisation, communication audiences and waitlist promotion.
Times of day are minutes from midnight, waiting is measured against an
explicit moment, and every ordering is deterministic down to the id.
"""

import dataclasses as _dataclasses
import itertools
from datetime import datetime

import seasonline.errors as _seasonline_errors
from seasonline.money import basis_points_of

_SEGMENTS = ("team", "player", "official")


@_dataclasses.dataclass(frozen=True, slots=True)
class PitchBooking:
    pitch_id: str  # pitch identifier
    starts_minute: int
    ends_minute: int


@_dataclasses.dataclass(slots=True, frozen=True)
class PitchUtilisation:
    pitch_id: str  # pitch summarised
    window_minutes: int
    booked_minutes: int
    utilisation_basis_points: int
    gaps: tuple[tuple[int, int], ...]
    changeover_shortfalls: tuple[tuple[int, int, int], ...]


@_dataclasses.dataclass(frozen=True, slots=True, eq=True)
class AudienceMember:
    person_id: int
    segment: str
    division: str  # division name, matched exactly
    status: str  # membership status, matched exactly


@_dataclasses.dataclass(eq=True, frozen=True, slots=True)
class AudienceReport:
    total_unique: int
    by_segment: tuple[tuple[str, int], ...]
    by_division: tuple[tuple[str, int], ...]
    duplicate_ids: tuple[int, ...]


@_dataclasses.dataclass(slots=True, eq=True, frozen=True)
class WaitlistEntry:
    entry_id: int
    team_id: int
    division_tier: int  # tier the team applied from
    priority_points: int
    joined_at: datetime


@_dataclasses.dataclass(frozen=True, eq=True, slots=True)
class Promotion:
    entry_id: int  # waitlist entry promoted
    rank: int
    score: int  # priority plus capped waiting plus fit
    waiting_days: int
    fit_points: int


def pitch_utilisation(bookings: tuple[PitchBooking, ...], pitch_id: str, open_minute: int,
                      close_minute: int, changeover_minutes: int = 15) -> PitchUtilisation:
    """Booked share of one pitch's day, with gaps and changeover shortfalls.
    Only bookings for ``pitch_id`` count; overlapping bookings on it are
    refused rather than double-counted.  A shortfall is any gap between
    consecutive bookings shorter than the changeover buffer, including
    back-to-back bookings with no gap at all.  Utilisation is floored
    basis points of the open window.
    """
    if not pitch_id.strip():
        raise _seasonline_errors.InputError("invalid_pitch", "pitch_id must be non-blank")
    if not 0 <= open_minute < close_minute <= 1440:
        raise _seasonline_errors.InputError("invalid_pitch_window", "window outside one day")
    if changeover_minutes < 0:
        raise _seasonline_errors.InputError("invalid_changeover", "changeover must not be negative")
    mine = sorted((b for b in bookings if b.pitch_id == pitch_id),
                  key=lambda b: (b.starts_minute, b.ends_minute))
    for booking in mine:
        if not 0 <= booking.starts_minute < booking.ends_minute <= 1440:
            raise _seasonline_errors.InputError("invalid_booking", "booking outside one day")
        if booking.starts_minute < open_minute or booking.ends_minute > close_minute:
            raise _seasonline_errors.InputError("booking_outside_window",
                                                "booking extends beyond the open window")
    gaps: list[tuple[int, int]] = []
    shortfalls: list[tuple[int, int, int]] = []
    for earlier, later in itertools.pairwise(mine):
        if later.starts_minute < earlier.ends_minute:
            raise _seasonline_errors.InputError("overlapping_pitch_bookings",
                                                "bookings overlap on this pitch")
        gap_minutes = later.starts_minute - earlier.ends_minute
        if gap_minutes > 0:
            gaps.append((earlier.ends_minute, later.starts_minute))
        if gap_minutes < changeover_minutes:
            shortfalls.append((earlier.ends_minute, later.starts_minute, gap_minutes))
    booked = sum(b.ends_minute - b.starts_minute for b in mine)
    window = close_minute - open_minute
    return PitchUtilisation(pitch_id, window, booked, basis_points_of(booked, window),
                            tuple(gaps), tuple(shortfalls))


def audience_segmentation(members: tuple[AudienceMember, ...], division: str | None = None,
                          statuses: tuple[str, ...] = ("active",)) -> AudienceReport:
    """Count a deduplicated communication audience by segment and division.
    The same person listed twice identically counts once and is reported
    in ``duplicate_ids``; the same id with conflicting facts is refused.
    Deduplication happens before the division/status filter, counts order
    by size descending then name, and matching is exact (no trimming).
    """
    if not statuses or len(set(statuses)) != len(statuses) or any(not s.strip() for s in statuses):
        raise _seasonline_errors.InputError("invalid_status_filter",
                                            "statuses must be unique and non-blank")
    if division is not None and not division.strip():
        raise _seasonline_errors.InputError("invalid_division_filter",
                                            "division filter must be non-blank")
    unique: dict[int, AudienceMember] = {}
    duplicate_ids: set[int] = set()
    for member in members:
        if member.person_id <= 0:
            raise _seasonline_errors.InputError("invalid_audience_member", "person_id not positive")
        if member.segment not in _SEGMENTS:
            raise _seasonline_errors.InputError("unknown_segment",
                                                f"unknown segment {member.segment!r}")
        if not member.division.strip() or not member.status.strip():
            raise _seasonline_errors.InputError("invalid_audience_member",
                                                "division and status must be non-blank")
        previous = unique.get(member.person_id)
        if previous is not None and previous != member:
            raise _seasonline_errors.InputError("conflicting_audience_member",
                                                f"person {member.person_id} listed with two facts")
        if previous is None:
            unique[member.person_id] = member
        if previous == member:
            duplicate_ids.add(member.person_id)
    selected = [m for m in unique.values()
                if m.status in statuses and (division is None or m.division == division)]
    segment_counts = {name: sum(1 for m in selected if m.segment == name) for name in _SEGMENTS}
    division_names = sorted({m.division for m in selected})
    division_counts = {name: sum(1 for m in selected if m.division == name)
                       for name in division_names}
    by_segment = tuple(sorted(((n, c) for n, c in segment_counts.items() if c > 0),
                              key=lambda row: (-row[1], row[0])))
    by_division = tuple(sorted(division_counts.items(), key=lambda row: (-row[1], row[0])))
    return AudienceReport(len(selected), by_segment, by_division, tuple(sorted(duplicate_ids)))


def waitlist_promotions(entries: tuple[WaitlistEntry, ...], target_tier: int, as_of: datetime,
                        capacity: int) -> tuple[Promotion, ...]:
    """Order waitlisted teams for promotion into a division tier.
    Score is priority points plus waiting days capped at 60 plus division
    fit (30 same tier, 20 one away, 10 two away); teams more than two
    tiers away are ineligible.  Ties break by earlier joining, then entry
    id, and at most ``capacity`` promotions are returned.
    """
    if target_tier not in range(1, 7):
        raise _seasonline_errors.InputError("invalid_target_tier", "target tier outside 1..6")
    if capacity < 0:
        raise _seasonline_errors.InputError("invalid_capacity", "capacity must not be negative")
    if len({e.entry_id for e in entries}) != len(entries):
        raise _seasonline_errors.InputError("duplicate_waitlist_entry", "entry ids must be unique")
    if len({e.team_id for e in entries}) != len(entries):
        raise _seasonline_errors.InputError("duplicate_waitlist_team", "team ids must be unique")
    scored: list[tuple[int, datetime, int, int, int]] = []
    for waitlist_entry in entries:
        if waitlist_entry.division_tier not in range(1, 7):
            raise _seasonline_errors.InputError("invalid_entry_tier", "entry tier outside 1..6")
        if waitlist_entry.priority_points < 0:
            raise _seasonline_errors.InputError("invalid_priority", "priority must not be negative")
        if waitlist_entry.joined_at > as_of:
            raise _seasonline_errors.InputError("joined_in_future", "entry joined after as_of")
        tier_gap = abs(waitlist_entry.division_tier - target_tier)
        if tier_gap <= 2:
            fit = 30 - 10 * tier_gap
            waiting = (as_of - waitlist_entry.joined_at).days
            score = waitlist_entry.priority_points + min(waiting, 60) + fit
            scored.append((score, waitlist_entry.joined_at, waitlist_entry.entry_id, waiting, fit))
    ordered = sorted(scored, key=lambda row: (-row[0], row[1], row[2]))
    return tuple(Promotion(row[2], rank, row[0], row[3], row[4])
                 for rank, row in enumerate(ordered[:capacity], start=1))
