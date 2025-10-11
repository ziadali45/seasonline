"""Team travel emissions by declared mode and distance.

Travel is priced in kilograms of CO2e at declared factors
per passenger-kilometre by mode; short flights that a coach
could cover are named separately, because mode shift on
short hops is where a league controls its footprint.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _travel_bad

__all__ = ("TravelBoard", "TravelLeg", "TravelLine", "travel_board")

MODE_FACTORS_GRAMS = {"coach": 30, "rail": 40, "car": 120,
                      "flight": 250}


class TravelLeg(NamedTuple):
    """One declared team travel leg."""

    travel_team: str
    travel_mode: str
    travel_distance_km: int
    travel_passengers: int


class TravelLine(NamedTuple):
    """Emissions verdict for one travel leg."""

    travel_line_team: str
    travel_line_mode: str
    travel_line_kg: int
    travel_line_verdict: str


class TravelBoard(NamedTuple):
    """All legs with short-flight count and total."""

    travel_lines: tuple[TravelLine, ...]
    travel_short_flights: int
    travel_total_kg: int


def travel_board(legs: Sequence[TravelLeg], *,
                 short_flight_km: int = 400) -> TravelBoard:
    """Travel emissions per leg at declared factors."""
    refuse_empty(legs, "travel_no_legs", "no travel legs declared")
    lines: list[TravelLine] = []
    short_flights = total_kg = 0
    for leg in legs:
        _travel_bad(leg.travel_mode not in MODE_FACTORS_GRAMS,
                    "travel_mode_unknown",
                    f"mode {leg.travel_mode!r} has no declared factor")
        refuse_negative("travel_count_negative",
                        f"team {leg.travel_team!r}",
                        leg.travel_distance_km, leg.travel_passengers)
        kg = (leg.travel_distance_km * leg.travel_passengers
              * MODE_FACTORS_GRAMS[leg.travel_mode] // 1000)
        verdict = ("short_flight"
                   if leg.travel_mode == "flight"
                   and leg.travel_distance_km <= short_flight_km
                   else "declared")
        short_flights += verdict == "short_flight"
        total_kg += kg
        lines.append(TravelLine(leg.travel_team, leg.travel_mode, kg,
                                verdict))
    lines.sort(key=lambda line: -line.travel_line_kg)
    return TravelBoard(tuple(lines), short_flights, total_kg)
