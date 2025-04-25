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


