"""Matchday gate engines over stored attendance and capacity.

No ticket, price or receipt row is stored, so every money figure
here is a declared model: stored ``result.attendance`` and
``venue.capacity`` judged at caller-supplied exact cent prices
and basis-point shares, named as such in every verdict.  A
fixture with no recorded attendance or no venue capacity is
counted as unmeasured, never read as a zero gate.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _gate_bad


class GateFixture(NamedTuple):
    """One fixture's stored gate facts, clubs already named."""

    gate_fixture_id: int
    gate_division: str
    gate_tier: int
    gate_home: str
    gate_away: str
    gate_on: date
    gate_status: str
    gate_attendance: int | None = None
    gate_capacity: int | None = None
    gate_venue: str | None = None


def checked_gate(fixtures: Sequence[GateFixture]) -> tuple[GateFixture, ...]:
    """Gate fixtures in date order, refusing malformed facts.

    Negative attendance or capacity would fabricate yield and
    fill rates downstream, so they refuse here; a played fixture
    may still lack either, which boards report as unmeasured.
    """
    _gate_bad(not fixtures, "gate_fixtures_empty", "at least one gate fixture is required")
    _gate_bad(any(row.gate_fixture_id < 1 for row in fixtures), "gate_fixture_id",
              "gate fixture id must be positive")
    _gate_bad(len({row.gate_fixture_id for row in fixtures}) != len(fixtures),
              "gate_fixture_duplicate", "gate fixture ids must be unique")
    _gate_bad(any(not row.gate_division.strip() or not row.gate_home.strip()
                  or not row.gate_away.strip() for row in fixtures), "gate_names_blank",
              "gate division and clubs must be named")
    _gate_bad(any(row.gate_home == row.gate_away for row in fixtures), "gate_club_self",
              "a club cannot host itself at the gate")
    _gate_bad(any(not 1 <= row.gate_tier <= 20 for row in fixtures), "gate_tier",
              "gate division tier must lie in 1..20")
    _gate_bad(any(row.gate_attendance is not None and row.gate_attendance < 0
                  for row in fixtures), "gate_attendance_negative",
              "recorded attendance must not be negative")
    _gate_bad(any(row.gate_capacity is not None and row.gate_capacity < 0
                  for row in fixtures), "gate_capacity_negative",
              "venue capacity must not be negative")
    return tuple(sorted(fixtures, key=lambda row: (row.gate_on, row.gate_fixture_id)))


