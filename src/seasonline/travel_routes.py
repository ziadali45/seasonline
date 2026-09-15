"""Away-travel route planning over declared venue distances.

A tour visits every declared venue exactly once and returns home.
Construction is nearest-neighbour from home with id tie-breaking;
improvement is deterministic 2-opt: the first strictly improving
segment reversal in scan order is applied and the scan restarts, so
the same distance table always yields the same tour.  Distances are
integer metres and must be symmetric and complete -- a missing or
asymmetric leg is refused, never treated as zero.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("RouteLeg", "Tour", "plan_tour", "split_tour",
           "tour_distance", "tour_saving")


class RouteLeg(NamedTuple):
    """One directed leg of a planned tour."""

    from_id: int
    to_id: int
    metres: int


class Tour(NamedTuple):
    """Ordered venue ids (home first and last) with exact totals."""

    order: tuple[int, ...]
    legs: tuple[RouteLeg, ...]
    total_metres: int
    longest_leg_metres: int


def _distance_table(
        distances: tuple[tuple[int, int, int], ...]) -> dict[tuple[int, int], int]:
    table: dict[tuple[int, int], int] = {}
    for from_id, to_id, metres in distances:
        if from_id == to_id:
            raise RefusalError("route_self_leg", f"venue {from_id} to itself")
        if isinstance(metres, bool) or not isinstance(metres, int) or metres <= 0:
            raise RefusalError("route_distance", "distances are positive metres")
        key = (min(from_id, to_id), max(from_id, to_id))
        if key in table and table[key] != metres:
            raise RefusalError(
                "route_asymmetric", f"leg {key} declared with two distances")
        table[key] = metres
    return table


def _leg(table: dict[tuple[int, int], int], from_id: int, to_id: int) -> int:
    key = (min(from_id, to_id), max(from_id, to_id))
    if key not in table:
        raise RefusalError("route_missing_leg", f"no distance declared for {key}")
    return table[key]


def tour_distance(order: tuple[int, ...],
                  distances: tuple[tuple[int, int, int], ...]) -> int:
    """Exact metres for an explicit order, home return included."""
    if len(order) < 2:
        raise RefusalError("route_no_venues", "a tour needs home and a venue")
    if len(set(order)) != len(order):
        raise RefusalError("route_duplicate_venue", "venues repeat in the order")
    table = _distance_table(distances)
    stops = (*order, order[0])
    return sum(_leg(table, stops[i], stops[i + 1]) for i in range(len(order)))


def _nearest_neighbour(home: int, venues: tuple[int, ...],
                       table: dict[tuple[int, int], int]) -> list[int]:
    remaining = set(venues)
    order = [home]
    while remaining:
        current = order[-1]
        nxt = min(remaining, key=lambda v: (_leg(table, current, v), v))
        order.append(nxt)
        remaining.remove(nxt)
    return order


def _two_opt(order: list[int], table: dict[tuple[int, int], int]) -> list[int]:
    """First-improvement 2-opt; home stays pinned at position zero."""
    improved = True
    while improved:
        improved = False
        for i in range(1, len(order) - 1):
            for j in range(i + 1, len(order)):
                before = (_leg(table, order[i - 1], order[i])
                          + _leg(table, order[j],
                                 order[j + 1] if j + 1 < len(order) else order[0]))
                after = (_leg(table, order[i - 1], order[j])
                         + _leg(table, order[i],
                                order[j + 1] if j + 1 < len(order) else order[0]))
                if after < before:
                    order[i:j + 1] = reversed(order[i:j + 1])
                    improved = True
                    break
            if improved:
                break
    return order


def plan_tour(home: int, venues: tuple[int, ...],
              distances: tuple[tuple[int, int, int], ...]) -> Tour:
    """Plan the shortest tour found by construction plus 2-opt."""
    if not venues:
        raise RefusalError("route_no_venues", "no venues declared")
    if home in venues:
        raise RefusalError("route_home_in_venues", "home is not a venue")
    if len(set(venues)) != len(venues):
        raise RefusalError("route_duplicate_venue", "venues repeat")
    table = _distance_table(distances)
    for venue in venues:
        _leg(table, home, venue)
    order = _two_opt(_nearest_neighbour(home, venues, table), table)
    stops = (*order, home)
    legs = tuple(RouteLeg(stops[i], stops[i + 1],
                          _leg(table, stops[i], stops[i + 1]))
                 for i in range(len(order)))
    return Tour(tuple(order), legs,
                sum(leg.metres for leg in legs),
                max(leg.metres for leg in legs))


def tour_saving(home: int, venues: tuple[int, ...],
                distances: tuple[tuple[int, int, int], ...]) -> int:
    """Metres saved against visiting venues in declared order."""
    declared = tour_distance((home, *venues), distances)
    return declared - plan_tour(home, venues, distances).total_metres


def split_tour(tour: Tour, max_day_metres: int) -> tuple[tuple[int, ...], ...]:
    """Split a tour into days no longer than the declared cap.

    A single leg longer than the cap refuses: the day cannot be
    driven as declared and must be re-planned, not silently split
    mid-leg.
    """
    if max_day_metres <= 0:
        raise RefusalError("route_day_cap", "day cap must be positive")
    days: list[tuple[int, ...]] = []
    current: list[int] = [tour.order[0]]
    driven = 0
    for leg in tour.legs:
        if leg.metres > max_day_metres:
            raise RefusalError(
                "route_leg_too_long",
                f"leg {leg.from_id}->{leg.to_id} is {leg.metres}m")
        if driven + leg.metres > max_day_metres:
            days.append(tuple(current))
            current = [leg.from_id]
            driven = 0
        current.append(leg.to_id)
        driven += leg.metres
    days.append(tuple(current))
    return tuple(days)
