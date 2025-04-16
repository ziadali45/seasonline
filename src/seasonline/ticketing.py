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
from seasonline.money import basis_points_of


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



class CapacityLine(NamedTuple):
    """One played fixture's attendance against venue capacity."""

    cap_fixture_id: int
    cap_division: str
    cap_home: str
    cap_away: str
    cap_on: date
    cap_venue: str | None
    cap_attendance: int | None
    cap_capacity: int | None
    cap_fill_basis_points: int | None
    cap_headroom: int | None
    cap_gate_cents: int | None
    cap_verdict: str


def capacity_lines(fixtures: Sequence[GateFixture], *, ticket_cents: int = 1000,
                   sellout_bp: int = 9500) -> tuple[CapacityLine, ...]:
    """Attendance, fill and modelled gate per played fixture.

    ``over_capacity`` is the reconciliation failure a turnstile
    audit exists to catch; ``unmeasured`` keeps a missing
    attendance or capacity visible instead of averaging it away.
    Rows sort fullest first, unmeasured last, then date.
    """
    _gate_bad(ticket_cents < 0, "gate_ticket_cents", "ticket price must not be negative")
    _gate_bad(not 1 <= sellout_bp <= 10000, "gate_sellout_bp",
              "sellout threshold must lie in 1..10000 basis points")
    cap_found: list[CapacityLine] = []
    for cap_row in checked_gate(fixtures):
        if cap_row.gate_status != "played":
            continue
        cap_fill = (basis_points_of(cap_row.gate_attendance, cap_row.gate_capacity)
                    if cap_row.gate_attendance is not None and cap_row.gate_capacity
                    else None)
        cap_head = (cap_row.gate_capacity - cap_row.gate_attendance
                    if cap_row.gate_attendance is not None
                    and cap_row.gate_capacity is not None else None)
        cap_verdict = ("unmeasured" if cap_fill is None else
                       "over_capacity" if cap_fill > 10000 else
                       "sellout" if cap_fill >= sellout_bp else
                       "healthy" if cap_fill >= 5000 else "sparse")
        cap_found.append(CapacityLine(cap_fixture_id=cap_row.gate_fixture_id,
            cap_division=cap_row.gate_division, cap_home=cap_row.gate_home,
            cap_away=cap_row.gate_away, cap_on=cap_row.gate_on,
            cap_venue=cap_row.gate_venue, cap_attendance=cap_row.gate_attendance,
            cap_capacity=cap_row.gate_capacity, cap_fill_basis_points=cap_fill,
            cap_headroom=cap_head,
            cap_gate_cents=(cap_row.gate_attendance * ticket_cents
                            if cap_row.gate_attendance is not None else None),
            cap_verdict=cap_verdict))
    return tuple(sorted(cap_found, key=lambda row: (
        row.cap_fill_basis_points is None, -(row.cap_fill_basis_points or 0),
        row.cap_on, row.cap_fixture_id)))
