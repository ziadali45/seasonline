"""Season gate boards: variance, concentration and forecast.

These judge the whole season's stored attendance together --
where the gate concentrates, how far turnstile counts fell
from a declared expected fill, and what the remaining
fixtures forecast at the season's own median crowd.  Money is
always the declared ticket price times a stored or forecast
crowd, exact cents, never a stored receipt invented here.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _board_bad
from seasonline.money import basis_points_of
from seasonline.ticketing import GateFixture, checked_gate


class TurnLine(NamedTuple):
    """One fixture's turnstile count against expected fill."""

    turn_fixture_id: int
    turn_home: str
    turn_away: str
    turn_on: date
    turn_expected: int | None
    turn_actual: int | None
    turn_variance: int | None
    turn_variance_basis_points: int | None
    turn_verdict: str


def turn_lines(fixtures: Sequence[GateFixture], *, expected_fill_bp: int = 7500,
               tolerance_bp: int = 1000) -> tuple[TurnLine, ...]:
    """No-show variance: expected crowd at declared fill vs actual.

    Expected is capacity times the declared fill, floored;
    variance beyond the tolerance share of expected is a
    ``shortfall`` (no-shows or a soft gate) or a ``surge``.
    Missing attendance or capacity stays ``unmeasured``.
    """
    _board_bad(not 0 <= expected_fill_bp <= 10000, "gate_expected_fill",
               "expected fill must lie in 0..10000 basis points")
    _board_bad(not 0 <= tolerance_bp <= 10000, "gate_turn_tolerance",
               "turnstile tolerance must lie in 0..10000 basis points")
    turn_found: list[TurnLine] = []
    for turn_row in checked_gate(fixtures):
        if turn_row.gate_status != "played":
            continue
        turn_expected = (turn_row.gate_capacity * expected_fill_bp // 10000
                         if turn_row.gate_capacity is not None else None)
        turn_variance = (turn_row.gate_attendance - turn_expected
                         if turn_row.gate_attendance is not None
                         and turn_expected is not None else None)
        turn_share = (basis_points_of(abs(turn_variance), turn_expected)
                      if turn_variance is not None and turn_expected else None)
        turn_verdict = ("unmeasured" if turn_variance is None else
                        "shortfall" if turn_variance < 0
                        and (turn_share or 0) > tolerance_bp else
                        "surge" if turn_variance > 0
                        and (turn_share or 0) > tolerance_bp else "as_expected")
        turn_found.append(TurnLine(turn_fixture_id=turn_row.gate_fixture_id,
            turn_home=turn_row.gate_home, turn_away=turn_row.gate_away,
            turn_on=turn_row.gate_on, turn_expected=turn_expected,
            turn_actual=turn_row.gate_attendance, turn_variance=turn_variance,
            turn_variance_basis_points=turn_share, turn_verdict=turn_verdict))
    return tuple(sorted(turn_found, key=lambda row: (row.turn_variance is None,
                                                     row.turn_variance or 0,
                                                     row.turn_on, row.turn_fixture_id)))


class ConcLine(NamedTuple):
    """One home club's share of the season gate."""

    conc_home: str
    conc_fixtures: int
    conc_attendance: int
    conc_gate_cents: int
    conc_share_basis_points: int
    conc_cumulative_basis_points: int
    conc_verdict: str


def conc_lines(fixtures: Sequence[GateFixture], *, ticket_cents: int = 1000,
               dominant_bp: int = 4000) -> tuple[ConcLine, ...]:
    """Gate concentration by home club, largest share first.

    Cumulative share down the ranking is the concentration
    reading: how much of the season gate the top clubs own.
    A club at or above ``dominant_bp`` is ``dominant``; the
    tail below a tenth of the gate is ``peripheral``.
    """
    _board_bad(ticket_cents < 0, "gate_conc_ticket", "ticket price must not be negative")
    _board_bad(not 1 <= dominant_bp <= 10000, "gate_conc_dominant",
               "dominant share must lie in 1..10000 basis points")
    conc_by_home: dict[str, list[int]] = {}
    for conc_row in checked_gate(fixtures):
        if conc_row.gate_status == "played" and conc_row.gate_attendance is not None:
            conc_slot = conc_by_home.setdefault(conc_row.gate_home, [0, 0])
            conc_slot[0] += 1
            conc_slot[1] += conc_row.gate_attendance
    conc_total = sum(slot[1] for slot in conc_by_home.values())
    conc_found: list[ConcLine] = []
    conc_cumulative = 0
    for conc_home, conc_slot in sorted(conc_by_home.items(),
                                       key=lambda item: (-item[1][1], item[0])):
        conc_share = basis_points_of(conc_slot[1], conc_total)
        conc_cumulative += conc_share
        conc_found.append(ConcLine(conc_home=conc_home, conc_fixtures=conc_slot[0],
            conc_attendance=conc_slot[1],
            conc_gate_cents=conc_slot[1] * ticket_cents,
            conc_share_basis_points=conc_share,
            conc_cumulative_basis_points=conc_cumulative,
            conc_verdict=("dominant" if conc_share >= dominant_bp else
                          "peripheral" if conc_share < 1000 else "material")))
    return tuple(conc_found)


class FcstLine(NamedTuple):
    """One division's remaining gate forecast at median crowd."""

    fcst_division: str
    fcst_played: int
    fcst_remaining: int
    fcst_median_attendance: int | None
    fcst_low_attendance: int | None
    fcst_high_attendance: int | None
    fcst_gate_cents: int | None
    fcst_low_cents: int | None
    fcst_high_cents: int | None
    fcst_verdict: str


def _median(values: list[int]) -> int:
    """Lower median of a non-empty crowd list, exact seats."""
    fcst_ordered = sorted(values)
    return fcst_ordered[(len(fcst_ordered) - 1) // 2]


def fcst_lines(fixtures: Sequence[GateFixture], *, ticket_cents: int = 1000,
               min_played: int = 3) -> tuple[FcstLine, ...]:
    """Remaining gate forecast per division at its median crowd.

    The forecast crowd is the division's own median recorded
    attendance, bracketed by its lower and upper quartile
    crowds; a division with fewer than ``min_played`` measured
    fixtures is ``thin_evidence`` and forecasts nothing rather
    than projecting from one big derby crowd.
    """
    _board_bad(ticket_cents < 0, "gate_fcst_ticket", "ticket price must not be negative")
    _board_bad(not 1 <= min_played <= 100, "gate_fcst_min_played",
               "minimum played evidence must lie in 1..100 fixtures")
    fcst_crowds: dict[str, list[int]] = {}
    fcst_remaining: dict[str, int] = {}
    for fcst_row in checked_gate(fixtures):
        if fcst_row.gate_status == "played" and fcst_row.gate_attendance is not None:
            fcst_crowds.setdefault(fcst_row.gate_division, []).append(
                fcst_row.gate_attendance)
        elif fcst_row.gate_status in ("scheduled", "confirmed"):
            fcst_remaining[fcst_row.gate_division] = (
                fcst_remaining.get(fcst_row.gate_division, 0) + 1)
    fcst_found: list[FcstLine] = []
    for fcst_division in sorted(set(fcst_crowds) | set(fcst_remaining)):
        fcst_played_crowds = sorted(fcst_crowds.get(fcst_division, []))
        fcst_left = fcst_remaining.get(fcst_division, 0)
        if len(fcst_played_crowds) < min_played:
            fcst_found.append(FcstLine(fcst_division=fcst_division,
                fcst_played=len(fcst_played_crowds), fcst_remaining=fcst_left,
                fcst_median_attendance=None, fcst_low_attendance=None,
                fcst_high_attendance=None, fcst_gate_cents=None,
                fcst_low_cents=None, fcst_high_cents=None,
                fcst_verdict="thin_evidence"))
            continue
        fcst_median = _median(fcst_played_crowds)
        fcst_low = fcst_played_crowds[len(fcst_played_crowds) // 4]
        fcst_high = fcst_played_crowds[(3 * len(fcst_played_crowds)) // 4]
        fcst_found.append(FcstLine(fcst_division=fcst_division,
            fcst_played=len(fcst_played_crowds), fcst_remaining=fcst_left,
            fcst_median_attendance=fcst_median, fcst_low_attendance=fcst_low,
            fcst_high_attendance=fcst_high,
            fcst_gate_cents=fcst_left * fcst_median * ticket_cents,
            fcst_low_cents=fcst_left * fcst_low * ticket_cents,
            fcst_high_cents=fcst_left * fcst_high * ticket_cents,
            fcst_verdict="complete" if fcst_left == 0 else "forecast"))
    return tuple(sorted(fcst_found, key=lambda row: (-(row.fcst_gate_cents or 0),
                                                     row.fcst_division)))
