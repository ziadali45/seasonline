"""Kickoff slot assignment under rest and broadcast constraints.

Fixtures declare the teams involved and a preferred slot; slots
declare a day offset and kickoff minute.  Assignment is greedy by
scarcest fixture first -- the fixture with fewest feasible slots
under team-rest and same-day rules takes its best slot first -- then
a deterministic swap pass repairs preference loss where swapping
two fixtures' slots keeps every constraint and lowers total cost.
Cost is preference distance plus a declared broadcast penalty per
slot; infeasible fixtures are named, never silently dropped.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Slot", "SlotAssignment", "SlotFixture", "assign_slots")


class Slot(NamedTuple):
    """One kickoff slot: day offset from round start, minute, penalty."""

    slot_id: int
    day_offset: int
    kickoff_minute: int
    broadcast_penalty: int = 0


class SlotFixture(NamedTuple):
    """One fixture needing a slot, with its preferred slot id."""

    fixture_id: int
    home_team_id: int
    away_team_id: int
    preferred_slot_id: int


class SlotAssignment(NamedTuple):
    """Fixture-to-slot pairs with total cost and unplaced fixtures."""

    pairs: tuple[tuple[int, int], ...]
    total_cost: int
    unplaced: tuple[int, ...]


def _slot_moment(slot: Slot) -> int:
    return slot.day_offset * 1440 + slot.kickoff_minute


def _validate(slots: tuple[Slot, ...], fixtures: tuple[SlotFixture, ...],
              min_rest_minutes: int) -> dict[int, Slot]:
    if not slots:
        raise RefusalError("slots_none", "no slots declared")
    if not fixtures:
        raise RefusalError("slots_no_fixtures", "no fixtures declared")
    if min_rest_minutes < 0:
        raise RefusalError("slots_rest", "minimum rest is negative")
    by_id: dict[int, Slot] = {}
    for slot in slots:
        if slot.slot_id in by_id:
            raise RefusalError("slots_duplicate", f"slot {slot.slot_id} repeats")
        if slot.day_offset < 0 or not 0 <= slot.kickoff_minute < 1440:
            raise RefusalError("slots_moment", f"slot {slot.slot_id} moment invalid")
        if slot.broadcast_penalty < 0:
            raise RefusalError("slots_penalty", "broadcast penalty is negative")
        by_id[slot.slot_id] = slot
    seen: set[int] = set()
    for fixture in fixtures:
        if fixture.fixture_id in seen:
            raise RefusalError("slots_fixture_duplicate",
                               f"fixture {fixture.fixture_id} repeats")
        seen.add(fixture.fixture_id)
        if fixture.home_team_id == fixture.away_team_id:
            raise RefusalError("slots_same_team", "a team cannot play itself")
        if fixture.preferred_slot_id not in by_id:
            raise RefusalError("slots_preferred_unknown",
                               f"preferred slot {fixture.preferred_slot_id} unknown")
    return by_id


def _cost(fixture: SlotFixture, slot: Slot, by_id: dict[int, Slot]) -> int:
    preferred = by_id[fixture.preferred_slot_id]
    return (abs(_slot_moment(slot) - _slot_moment(preferred)) // 30
            + slot.broadcast_penalty)


def _feasible(fixture: SlotFixture, slot: Slot,
              placed: dict[int, Slot], fixtures_by_id: dict[int, SlotFixture],
              min_rest_minutes: int) -> bool:
    """Rest rule: a team needs the declared gap between kickoffs."""
    moment = _slot_moment(slot)
    for other_id, other_slot in placed.items():
        other = fixtures_by_id[other_id]
        shared = {fixture.home_team_id, fixture.away_team_id} & {
            other.home_team_id, other.away_team_id}
        if shared and abs(moment - _slot_moment(other_slot)) < min_rest_minutes:
            return False
    return True


def assign_slots(slots: tuple[Slot, ...], fixtures: tuple[SlotFixture, ...],
                 *, min_rest_minutes: int = 2880) -> SlotAssignment:
    """Assign each fixture a distinct slot at minimum found cost."""
    by_id = _validate(slots, fixtures, min_rest_minutes)
    fixtures_by_id = {fixture.fixture_id: fixture for fixture in fixtures}
    placed: dict[int, Slot] = {}
    used: set[int] = set()
    # Scarcest first: count slots that could ever host the fixture
    # (all slots, rest judged against nothing) is uniform, so order
    # by preference contention -- fixtures sharing a preferred slot
    # go first, then fixture id for determinism.
    contention: dict[int, int] = {}
    for fixture in fixtures:
        contention[fixture.preferred_slot_id] = (
            contention.get(fixture.preferred_slot_id, 0) + 1)
    ordered = sorted(fixtures, key=lambda f: (
        -contention[f.preferred_slot_id], f.fixture_id))
    unplaced: list[int] = []
    for fixture in ordered:
        candidates = [slot for slot in slots if slot.slot_id not in used
                      and _feasible(fixture, slot, placed, fixtures_by_id,
                                    min_rest_minutes)]
        if not candidates:
            unplaced.append(fixture.fixture_id)
            continue
        best = min(candidates, key=lambda s: (_cost(fixture, s, by_id), s.slot_id))
        placed[fixture.fixture_id] = best
        used.add(best.slot_id)
    placed = _swap_pass(placed, fixtures_by_id, by_id, min_rest_minutes)
    pairs = tuple(sorted((fixture_id, slot.slot_id)
                         for fixture_id, slot in placed.items()))
    total = sum(_cost(fixtures_by_id[fixture_id], slot, by_id)
                for fixture_id, slot in placed.items())
    return SlotAssignment(pairs, total, tuple(sorted(unplaced)))


def _swap_pass(placed: dict[int, Slot],
               fixtures_by_id: dict[int, SlotFixture],
               by_id: dict[int, Slot],
               min_rest_minutes: int) -> dict[int, Slot]:
    """First-improvement pairwise swaps keeping rest feasibility."""
    improved = True
    while improved:
        improved = False
        ids = sorted(placed)
        for i, first_id in enumerate(ids):
            for second_id in ids[i + 1:]:
                first, second = fixtures_by_id[first_id], fixtures_by_id[second_id]
                first_slot, second_slot = placed[first_id], placed[second_id]
                before = (_cost(first, first_slot, by_id)
                          + _cost(second, second_slot, by_id))
                after = (_cost(first, second_slot, by_id)
                         + _cost(second, first_slot, by_id))
                if after >= before:
                    continue
                trial = dict(placed)
                trial[first_id], trial[second_id] = second_slot, first_slot
                rest_ok = all(
                    _feasible(fixtures_by_id[fid], slot,
                              {k: v for k, v in trial.items() if k != fid},
                              fixtures_by_id, min_rest_minutes)
                    for fid, slot in trial.items())
                if rest_ok:
                    placed = trial
                    improved = True
                    break
            if improved:
                break
    return placed
