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
               "venue capacity must not be negative")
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
