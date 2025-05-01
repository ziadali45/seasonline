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
from seasonline.money import allocate_cents, basis_points_of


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
              "gate venue capacity must not be negative")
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


class MixLine(NamedTuple):
    """One fixture's modelled ticket-category mix and yield."""

    mix_fixture_id: int
    mix_home: str
    mix_away: str
    mix_on: date
    mix_attendance: int
    mix_adult: int
    mix_concession: int
    mix_complimentary: int
    mix_gate_cents: int
    mix_yield_cents: int
    mix_paid_share_basis_points: int
    mix_verdict: str


def mix_lines(fixtures: Sequence[GateFixture], *, adult_bp: int = 7000,
              concession_bp: int = 2000, adult_cents: int = 1200,
              concession_cents: int = 600) -> tuple[MixLine, ...]:
    """Category mix per played fixture at declared shares/prices.

    No category sale is stored, so shares are the operator's
    declared model and the remainder is complimentary; counts
    allocate attendance exactly (largest remainder), so adult,
    concession and complimentary always sum to the recorded
    crowd.  Unmeasured fixtures are excluded here and counted
    by the capacity board instead of being modelled as empty.
    """
    _gate_bad(not 0 <= adult_bp <= 10000 or not 0 <= concession_bp <= 10000
              or adult_bp + concession_bp > 10000, "gate_mix_shares",
              "adult and concession shares must sum to at most 10000 basis points")
    _gate_bad(adult_cents < 0 or concession_cents < 0, "gate_mix_prices",
              "category prices must not be negative")
    mix_found: list[MixLine] = []
    mix_weights = [adult_bp, concession_bp, 10000 - adult_bp - concession_bp]
    for mix_row in checked_gate(fixtures):
        if mix_row.gate_status != "played" or mix_row.gate_attendance is None:
            continue
        mix_adult, mix_concession, mix_comp = allocate_cents(
            mix_row.gate_attendance, mix_weights)
        mix_gate = mix_adult * adult_cents + mix_concession * concession_cents
        mix_paid = mix_adult + mix_concession
        mix_found.append(MixLine(mix_fixture_id=mix_row.gate_fixture_id,
            mix_home=mix_row.gate_home, mix_away=mix_row.gate_away,
            mix_on=mix_row.gate_on, mix_attendance=mix_row.gate_attendance,
            mix_adult=mix_adult, mix_concession=mix_concession,
            mix_complimentary=mix_comp, mix_gate_cents=mix_gate,
            mix_yield_cents=(mix_gate // mix_row.gate_attendance
                             if mix_row.gate_attendance else 0),
            mix_paid_share_basis_points=basis_points_of(
                mix_paid, mix_row.gate_attendance),
            mix_verdict=("comp_heavy" if mix_comp > mix_paid else
                         "concession_heavy" if mix_concession > mix_adult
                         else "adult_led")))
    return tuple(sorted(mix_found, key=lambda row: (-row.mix_gate_cents,
                                                    row.mix_on, row.mix_fixture_id)))


class SplitLine(NamedTuple):
    """One fixture's gate split home, away and league levy."""

    split_fixture_id: int
    split_home: str
    split_away: str
    split_on: date
    split_gate_cents: int
    split_home_cents: int
    split_away_cents: int
    split_levy_cents: int
    split_verdict: str


def split_lines(fixtures: Sequence[GateFixture], *, ticket_cents: int = 1000,
                home_bp: int = 6000, away_bp: int = 3000,
                levy_bp: int = 1000) -> tuple[SplitLine, ...]:
    """Exact home/away/levy split of each modelled gate.

    Shares must sum to exactly 10000 basis points -- a split
    that leaves a remainder unowned is refused, never parked
    with the home club by default.  Allocation is largest
    remainder, so the three shares sum to the gate to the cent
    however awkward the attendance.  ``levy_heavy`` flags a
    levy share above the away share, the usual dispute shape.
    """
    _gate_bad(ticket_cents < 0, "gate_split_ticket", "ticket price must not be negative")
    _gate_bad(min(home_bp, away_bp, levy_bp) < 0
              or home_bp + away_bp + levy_bp != 10000, "gate_split_shares",
              "home, away and levy shares must sum to exactly 10000 basis points")
    split_found: list[SplitLine] = []
    for split_row in checked_gate(fixtures):
        if split_row.gate_status != "played" or split_row.gate_attendance is None:
            continue
        split_gate = split_row.gate_attendance * ticket_cents
        split_home, split_away, split_levy = allocate_cents(
            split_gate, [home_bp, away_bp, levy_bp])
        split_found.append(SplitLine(split_fixture_id=split_row.gate_fixture_id,
            split_home=split_row.gate_home, split_away=split_row.gate_away,
            split_on=split_row.gate_on, split_gate_cents=split_gate,
            split_home_cents=split_home, split_away_cents=split_away,
            split_levy_cents=split_levy,
            split_verdict=("levy_heavy" if levy_bp > away_bp else
                           "away_led" if away_bp > home_bp else "home_led")))
    return tuple(sorted(split_found, key=lambda row: (-row.split_gate_cents,
                                                      row.split_on, row.split_fixture_id)))


class CompLine(NamedTuple):
    """One fixture's complimentary allocation against its cap."""

    comp_fixture_id: int
    comp_home: str
    comp_away: str
    comp_on: date
    comp_capacity: int | None
    comp_allocated: int
    comp_cap: int | None
    comp_excess: int | None
    comp_share_basis_points: int | None
    comp_verdict: str


def comp_lines(fixtures: Sequence[GateFixture], *, comp_per_fixture: int = 20,
               comp_cap_bp: int = 500) -> tuple[CompLine, ...]:
    """Complimentary audit at a declared allocation and cap.

    No complimentary issue is stored, so the allocation is the
    operator's declared per-fixture number judged against a
    capacity-share cap; a venue with no stored capacity is
    ``unmeasured``, never passed by default.  Excess is exact
    seats over cap, the number a gate audit must claw back.
    """
    _gate_bad(comp_per_fixture < 0, "gate_comp_allocation",
              "complimentary allocation must not be negative")
    _gate_bad(not 0 <= comp_cap_bp <= 10000, "gate_comp_cap",
              "complimentary cap must lie in 0..10000 basis points")
    comp_found: list[CompLine] = []
    for comp_row in checked_gate(fixtures):
        if comp_row.gate_status not in ("played", "scheduled", "confirmed"):
            continue
        comp_cap = (comp_row.gate_capacity * comp_cap_bp // 10000
                    if comp_row.gate_capacity is not None else None)
        comp_excess = (max(0, comp_per_fixture - comp_cap)
                       if comp_cap is not None else None)
        comp_found.append(CompLine(comp_fixture_id=comp_row.gate_fixture_id,
            comp_home=comp_row.gate_home, comp_away=comp_row.gate_away,
            comp_on=comp_row.gate_on, comp_capacity=comp_row.gate_capacity,
            comp_allocated=comp_per_fixture, comp_cap=comp_cap,
            comp_excess=comp_excess,
            comp_share_basis_points=(basis_points_of(comp_per_fixture,
                                                     comp_row.gate_capacity)
                                     if comp_row.gate_capacity else None),
            comp_verdict=("unmeasured" if comp_cap is None else
                          "over_cap" if comp_excess else "within_cap")))
    return tuple(sorted(comp_found, key=lambda row: (-(row.comp_excess or 0),
                                                     row.comp_on, row.comp_fixture_id)))
