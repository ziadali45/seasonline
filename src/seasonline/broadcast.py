"""Media fixture-window engines over stored kickoff facts.

No broadcast slot, channel or rights row is stored, so these
judge the stored schedule itself: kickoff time, division match
minutes, venue floodlights/capacity/status and the original
date a moved fixture left.  Windows and blackouts are declared
by the operator in exact minutes; nothing here invents a
broadcaster's pick.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _media_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import overlaps


class MediaFixture(NamedTuple):
    """One fixture's stored scheduling and venue facts."""

    media_fixture_id: int
    media_division: str
    media_tier: int
    media_home: str
    media_away: str
    media_on: date
    media_kickoff_minutes: int
    media_match_minutes: int
    media_status: str
    media_round: int = 1
    media_venue: str | None = None
    media_capacity: int | None = None
    media_floodlights: bool = False
    media_venue_status: str | None = None
    media_originally_on: date | None = None
    media_home_points: int = 0
    media_away_points: int = 0


def checked_media(fixtures: Sequence[MediaFixture]) -> tuple[MediaFixture, ...]:
    """Media fixtures in kickoff order, refusing malformed facts."""
    _media_bad(not fixtures, "media_fixtures_empty",
               "at least one media fixture is required")
    _media_bad(any(row.media_fixture_id < 1 for row in fixtures), "media_fixture_id",
               "media fixture id must be positive")
    _media_bad(len({row.media_fixture_id for row in fixtures}) != len(fixtures),
               "media_fixture_duplicate", "media fixture ids must be unique")
    _media_bad(any(not row.media_division.strip() or not row.media_home.strip()
                   or not row.media_away.strip() for row in fixtures),
               "media_names_blank", "media division and clubs must be named")
    _media_bad(any(row.media_home == row.media_away for row in fixtures),
               "media_club_self", "a club cannot feature against itself")
    _media_bad(any(not 0 <= row.media_kickoff_minutes < 1440 for row in fixtures),
               "media_kickoff", "kickoff must lie in 0..1439 minutes")
    _media_bad(any(not 10 <= row.media_match_minutes <= 300 for row in fixtures),
               "media_match_minutes", "match minutes must lie in 10..300")
    _media_bad(any(row.media_capacity is not None and row.media_capacity < 0
                   for row in fixtures), "media_capacity_negative",
               "media venue capacity must not be negative")
    return tuple(sorted(fixtures, key=lambda row: (row.media_on,
                                                   row.media_kickoff_minutes,
                                                   row.media_fixture_id)))



class SlotLine(NamedTuple):
    """One broadcast window holding overlapping fixtures."""

    slot_on: date
    slot_starts_minutes: int
    slot_ends_minutes: int
    slot_fixture_ids: tuple[int, ...]
    slot_divisions: tuple[str, ...]
    slot_overlap_minutes: int
    slot_verdict: str


def slot_lines(fixtures: Sequence[MediaFixture], *,
               turnaround_minutes: int = 30) -> tuple[SlotLine, ...]:
    """Overlapping fixture windows a single slot cannot carry.

    Fixtures whose match-plus-turnaround windows overlap on one
    day form one slot group; a group spanning divisions is a
    ``cross_division`` clash, inside one division a ``same_slot``
    pile-up.  Touching windows do not clash.
    """
    _media_bad(not 0 <= turnaround_minutes <= 240, "media_turnaround",
               "broadcast turnaround must lie in 0..240 minutes")
    slot_live = [row for row in checked_media(fixtures)
                 if row.media_status in ("scheduled", "confirmed", "postponed")]
    slot_groups: list[list[MediaFixture]] = []
    for slot_row in slot_live:
        slot_end = (slot_row.media_kickoff_minutes + slot_row.media_match_minutes
                    + turnaround_minutes)
        slot_placed = False
        for slot_group in slot_groups:
            slot_group_end = max(row.media_kickoff_minutes + row.media_match_minutes
                                 + turnaround_minutes for row in slot_group)
            if slot_group[0].media_on == slot_row.media_on and overlaps(
                    slot_group[0].media_kickoff_minutes, slot_group_end,
                    slot_row.media_kickoff_minutes, slot_end):
                slot_group.append(slot_row)
                slot_placed = True
                break
        if not slot_placed:
            slot_groups.append([slot_row])
    slot_found: list[SlotLine] = []
    for slot_group in slot_groups:
        if len(slot_group) < 2:
            continue
        slot_starts = min(row.media_kickoff_minutes for row in slot_group)
        slot_ends = max(row.media_kickoff_minutes + row.media_match_minutes
                        + turnaround_minutes for row in slot_group)
        slot_divisions = tuple(sorted({row.media_division for row in slot_group}))
        slot_found.append(SlotLine(slot_on=slot_group[0].media_on,
            slot_starts_minutes=slot_starts, slot_ends_minutes=slot_ends,
            slot_fixture_ids=tuple(sorted(row.media_fixture_id for row in slot_group)),
            slot_divisions=slot_divisions,
            slot_overlap_minutes=sum(row.media_match_minutes + turnaround_minutes
                                     for row in slot_group) - (slot_ends - slot_starts),
            slot_verdict=("cross_division" if len(slot_divisions) > 1
                          else "same_slot")))
    return tuple(sorted(slot_found, key=lambda row: (row.slot_on, row.slot_starts_minutes)))


class EveLine(NamedTuple):
    """One evening fixture's floodlight and venue-hours audit."""

    eve_fixture_id: int
    eve_division: str
    eve_home: str
    eve_away: str
    eve_on: date
    eve_kickoff_minutes: int
    eve_ends_minutes: int
    eve_venue: str | None
    eve_verdict: str
    eve_blockers: tuple[str, ...]


def eve_lines(fixtures: Sequence[MediaFixture], *, evening_minutes: int = 1020,
              latest_finish_minutes: int = 1380) -> tuple[EveLine, ...]:
    """Evening fixtures that cannot be played under lights.

    An evening kickoff needs a named active venue with
    floodlights and a finish by ``latest_finish_minutes``;
    daytime fixtures are excluded, not passed as evening-ready.
    """
    _media_bad(not 0 <= evening_minutes < latest_finish_minutes <= 1440,
               "media_eve_span", "evening window must lie inside one day")
    eve_found: list[EveLine] = []
    for eve_row in checked_media(fixtures):
        if eve_row.media_status in ("scheduled", "confirmed", "postponed") and (
                eve_row.media_kickoff_minutes >= evening_minutes):
            eve_ends = eve_row.media_kickoff_minutes + eve_row.media_match_minutes
            eve_blockers = tuple(code for code, bad in (
                ("no_venue", eve_row.media_venue is None),
                ("venue_not_active", eve_row.media_venue is not None
                 and eve_row.media_venue_status != "active"),
                ("no_floodlights", not eve_row.media_floodlights),
                ("finish_too_late", eve_ends > latest_finish_minutes)) if bad)
            eve_found.append(EveLine(eve_fixture_id=eve_row.media_fixture_id,
                eve_division=eve_row.media_division, eve_home=eve_row.media_home,
                eve_away=eve_row.media_away, eve_on=eve_row.media_on,
                eve_kickoff_minutes=eve_row.media_kickoff_minutes,
                eve_ends_minutes=eve_ends, eve_venue=eve_row.media_venue,
                eve_verdict="blocked" if eve_blockers else "lit",
                eve_blockers=eve_blockers))
    return tuple(sorted(eve_found, key=lambda row: (row.eve_verdict != "blocked",
                                                    row.eve_on, row.eve_fixture_id)))


class BalLine(NamedTuple):
    """One club's kickoff-slot exposure balance."""

    bal_club: str
    bal_fixtures: int
    bal_prime: int
    bal_evening: int
    bal_daytime: int
    bal_prime_share_basis_points: int
    bal_verdict: str


def bal_lines(fixtures: Sequence[MediaFixture], *, prime_start_minutes: int = 1020,
              prime_end_minutes: int = 1200,
              max_prime_share_bp: int = 6000) -> tuple[BalLine, ...]:
    """Prime-slot exposure per club across home and away.

    A club above ``max_prime_share_bp`` of its fixtures in the
    prime window is ``prime_heavy``; one with none is
    ``prime_starved`` -- both are exposure imbalances a media
    plan should be able to explain club by club.
    """
    _media_bad(not 0 <= prime_start_minutes < prime_end_minutes <= 1440,
               "media_bal_prime", "prime window must lie inside one day")
    _media_bad(not 1 <= max_prime_share_bp <= 10000, "media_bal_cap",
               "prime share cap must lie in 1..10000 basis points")
    bal_by_club: dict[str, list[int]] = {}
    for bal_row in checked_media(fixtures):
        if bal_row.media_status in ("scheduled", "confirmed", "postponed", "played"):
            for bal_club in (bal_row.media_home, bal_row.media_away):
                bal_slot = bal_by_club.setdefault(bal_club, [0, 0, 0])
                bal_slot[0] += 1
                if prime_start_minutes <= bal_row.media_kickoff_minutes < prime_end_minutes:
                    bal_slot[1] += 1
                elif bal_row.media_kickoff_minutes >= prime_end_minutes:
                    bal_slot[2] += 1
    bal_found: list[BalLine] = []
    for bal_club, bal_slot in sorted(bal_by_club.items()):
        bal_share = basis_points_of(bal_slot[1], bal_slot[0])
        bal_found.append(BalLine(bal_club=bal_club, bal_fixtures=bal_slot[0],
            bal_prime=bal_slot[1], bal_evening=bal_slot[2],
            bal_daytime=bal_slot[0] - bal_slot[1] - bal_slot[2],
            bal_prime_share_basis_points=bal_share,
            bal_verdict=("prime_heavy" if bal_share > max_prime_share_bp else
                         "prime_starved" if bal_slot[1] == 0 else "balanced")))
    return tuple(sorted(bal_found, key=lambda row: (
        -row.bal_prime_share_basis_points, row.bal_club)))
