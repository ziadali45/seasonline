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
