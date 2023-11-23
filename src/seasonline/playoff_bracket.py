"""Bracket field plan: sizing, bye allocation and first-round pairings.

A field need not be a power of two.  The bracket is sized to the next
power of two and the fold pairing (seed ``s`` meets ``size + 1 - s``)
hands the absent seeds' opponents a bye, which always lands on the
highest seeds: with six entrants in an eight bracket, seeds 1 and 2
sit out the first round while 3 plays 6 and 4 plays 5.  Pure and
deterministic; the domain layer stores exactly this plan.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import InputError

ROUND_NAMES = {2: "final", 4: "semi-final", 8: "quarter-final",
               16: "round-of-16", 32: "round-of-32", 64: "round-of-64"}
MAX_ENTRANTS = 64


class Pairing(NamedTuple):
    """One first-round slot; ``away_seed`` is None exactly for a bye."""

    slot_number: int
    home_seed: int
    away_seed: int | None


class FieldPlan(NamedTuple):
    """Sizing of one bracket field, derived from the entrant count."""

    entrants: int
    bracket_size: int
    byes: int
    first_round_matches: int
    total_slots: int
    rounds: tuple[str, ...]


def _check_entrants(entrants: int) -> None:
    if not 2 <= entrants <= MAX_ENTRANTS:
        raise InputError("bracket_entrants",
                         f"entrants must lie in 2..{MAX_ENTRANTS}, got {entrants}")


def bracket_size(entrants: int) -> int:
    """Smallest power-of-two bracket holding ``entrants`` teams."""
    _check_entrants(entrants)
    size = 2
    while size < entrants:
        size *= 2
    return size


def seed_order(size: int) -> list[int]:
    """Standard bracket seed order for ``size`` (a power of two)."""
    if size < 2 or size & (size - 1) or size > MAX_ENTRANTS:
        raise InputError("bracket_size",
                         f"bracket size must be a power of two in 2..{MAX_ENTRANTS}")
    order = [1, 2]
    while len(order) < size:
        doubled = len(order) * 2
        order = [seed for pair in ((s, doubled + 1 - s) for s in order)
                 for seed in pair]
    return order


def field_plan(entrants: int) -> FieldPlan:
    """Size, bye count, match count and round names for a field."""
    size = bracket_size(entrants)
    byes = size - entrants
    rounds = [ROUND_NAMES[round_size] for round_size in
              (size >> shift for shift in range(size.bit_length() - 1))]
    return FieldPlan(entrants=entrants, bracket_size=size, byes=byes,
                     first_round_matches=entrants - size // 2,
                     total_slots=size - 1, rounds=tuple(rounds))


def first_round_pairings(entrants: int) -> tuple[Pairing, ...]:
    """Fold pairings for the opening round, byes marked by a None away seed.

    The higher seed is always the home side of a pairing, so a bye
    recipient is the home seed of its slot and advances as such.
    """
    order = seed_order(field_plan(entrants).bracket_size)
    pairings: list[Pairing] = []
    for slot in range(len(order) // 2):
        first, second = order[2 * slot], order[2 * slot + 1]
        home, away = min(first, second), max(first, second)
        pairings.append(Pairing(slot + 1, home,
                                away if away <= entrants else None))
    return tuple(pairings)


def bye_seeds(entrants: int) -> tuple[int, ...]:
    """Seeds receiving a first-round bye, best seed first."""
    return tuple(pairing.home_seed for pairing in first_round_pairings(entrants)
                 if pairing.away_seed is None)


def round_name_for_size(size: int) -> str:
    """Round label for a bracket of ``size``; unknown sizes refuse."""
    seed_order(size)
    return ROUND_NAMES[size]


def size_for_round(round_name: str) -> int:
    """Bracket size whose opening round carries ``round_name``."""
    for size, name in ROUND_NAMES.items():
        if name == round_name:
            return size
    raise InputError("bracket_round", f"unknown round name {round_name!r}")


def chalk_path(seed: int, entrants: int) -> tuple[tuple[str, int | None], ...]:
    """Opponent seed per round if the higher seed always wins.

    A None opponent marks the bye round.  Later opponents are the best
    seed the fold can send into this seed's slot, which is the path a
    favourite must actually prepare for.
    """
    plan = field_plan(entrants)
    if not 1 <= seed <= entrants:
        raise InputError("bracket_seed",
                         f"seed must lie in 1..{entrants}, got {seed}")
    path: list[tuple[str, int | None]] = []
    slot_seed = seed
    for chalk_size in (plan.bracket_size >> shift
                       for shift in range(plan.bracket_size.bit_length() - 1)):
        opponent = chalk_size + 1 - slot_seed
        path.append((ROUND_NAMES[chalk_size],
                     opponent if opponent <= entrants else None))
        slot_seed = min(slot_seed, opponent)
    return tuple(path)
