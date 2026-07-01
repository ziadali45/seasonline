"""Travel carbon accounting for away fixtures.

Each trip declares distance, mode and party size; emission factors
are declared grams of CO2e per passenger-kilometre per mode, so the
club's factors are evidence in the input, not constants buried in
code.  Totals are exact grams.  The reduction planner ranks mode
switches by grams saved per extra minute, so a slower cleaner leg
is chosen only where the trade is declared worthwhile.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("DEFAULT_FACTORS", "SwitchOption", "Trip",
           "offset_cost_cents", "plan_reductions", "season_total",
           "trip_grams")

DEFAULT_FACTORS = {"coach": 27, "rail": 14, "car": 171, "flight": 255,
                   "ferry": 19}


class Trip(NamedTuple):
    """One away trip: distance, mode, travellers, minutes."""

    trip_id: int
    distance_km: int
    mode: str
    travellers: int
    minutes: int


class SwitchOption(NamedTuple):
    """One mode switch: grams saved for minutes added."""

    trip_id: int
    from_mode: str
    to_mode: str
    saved_grams: int
    added_minutes: int


def _factors(factors: dict[str, int] | None) -> dict[str, int]:
    merged = dict(DEFAULT_FACTORS)
    if factors:
        for mode, grams in factors.items():
            if grams < 0:
                raise RefusalError("carbon_factor", f"factor for {mode} is negative")
            merged[mode] = grams
    return merged


def _check_trip(trip: Trip, factors: dict[str, int]) -> None:
    if trip.distance_km <= 0:
        raise RefusalError("carbon_distance", "distance must be positive")
    if trip.travellers <= 0:
        raise RefusalError("carbon_travellers", "travellers must be positive")
    if trip.minutes <= 0:
        raise RefusalError("carbon_minutes", "minutes must be positive")
    if trip.mode not in factors:
        raise RefusalError("carbon_mode_unknown", f"no factor for {trip.mode!r}")


def trip_grams(trip: Trip, factors: dict[str, int] | None = None) -> int:
    """Exact grams for one trip: distance x travellers x factor."""
    merged = _factors(factors)
    _check_trip(trip, merged)
    return trip.distance_km * trip.travellers * merged[trip.mode]


def season_total(trips: tuple[Trip, ...],
                 factors: dict[str, int] | None = None) -> dict[str, object]:
    """Season grams with per-mode split and the heaviest trip named."""
    if not trips:
        raise RefusalError("carbon_no_trips", "no trips declared")
    if len({trip.trip_id for trip in trips}) != len(trips):
        raise RefusalError("carbon_duplicate_trip", "trip ids repeat")
    merged = _factors(factors)
    per_mode: dict[str, int] = {}
    heaviest_id, heaviest = trips[0].trip_id, -1
    for trip in trips:
        grams = trip_grams(trip, merged)
        per_mode[trip.mode] = per_mode.get(trip.mode, 0) + grams
        if grams > heaviest:
            heaviest_id, heaviest = trip.trip_id, grams
    total = sum(per_mode.values())
    return {"total_grams": total, "total_kg": total // 1000,
            "per_mode_grams": dict(sorted(per_mode.items())),
            "heaviest_trip_id": heaviest_id, "heaviest_grams": heaviest,
            "trips": len(trips)}


def plan_reductions(trips: tuple[Trip, ...], *,
                    alternatives: dict[int, tuple[Trip, ...]],
                    max_added_minutes: int,
                    factors: dict[str, int] | None = None,
                    ) -> tuple[SwitchOption, ...]:
    """Greedy switches by grams saved per added minute, budget-bound.

    Alternatives are declared per trip (same trip id, cleaner mode,
    longer minutes).  Only switches that actually save grams enter;
    the plan stops when the added-minutes budget is spent, naming
    every switch taken in the order taken.
    """
    if max_added_minutes < 0:
        raise RefusalError("carbon_budget", "minutes budget is negative")
    merged = _factors(factors)
    options: list[SwitchOption] = []
    for trip in trips:
        _check_trip(trip, merged)
        current = trip_grams(trip, merged)
        for alternative in alternatives.get(trip.trip_id, ()):
            if alternative.trip_id != trip.trip_id:
                raise RefusalError("carbon_alternative_id",
                                   "alternative names another trip")
            _check_trip(alternative, merged)
            saved = current - trip_grams(alternative, merged)
            added = alternative.minutes - trip.minutes
            if saved > 0 and added >= 0:
                options.append(SwitchOption(trip.trip_id, trip.mode,
                                            alternative.mode, saved, added))
    options.sort(key=lambda option: (
        -(option.saved_grams * 1000 // max(1, option.added_minutes)),
        option.trip_id, option.to_mode))
    chosen: list[SwitchOption] = []
    spent = 0
    switched: set[int] = set()
    for option in options:
        if option.trip_id in switched:
            continue
        if spent + option.added_minutes > max_added_minutes:
            continue
        chosen.append(option)
        switched.add(option.trip_id)
        spent += option.added_minutes
    return tuple(chosen)


def offset_cost_cents(total_grams: int, *, cents_per_tonne: int) -> int:
    """Offset cost for a gram total at a declared tonne price."""
    if total_grams < 0 or cents_per_tonne < 0:
        raise RefusalError("carbon_offset", "grams and price are non-negative")
    return -(-total_grams * cents_per_tonne // 1_000_000)
