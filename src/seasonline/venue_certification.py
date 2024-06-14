"""Venue certification, inspection and hosting eligibility.

Pure functions over caller-supplied venue facts and inspection
scores.  Certification is a ladder (A highest): a venue holds the
highest level whose every requirement it meets, and the blockers
for the next level up are named so remedial work has a target.
Inspection scores expire, remedial items carry deadlines, and a
division tier may only be hosted at or above its certified floor.
Nothing is derated or upgraded silently.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _venue_bad

SURFACES = ("grass", "hybrid", "artificial", "hard")


class VenueFacts(NamedTuple):
    """Physical facts a certification judgement reads."""

    facts_capacity: int
    facts_floodlight_lux: int
    facts_surface: str
    facts_pitches: int
    facts_changing_rooms: int = 2


class Certification(NamedTuple):
    """Certified level plus what the next level up still needs."""

    certified_level: str
    certified_next_level: str | None
    certified_next_blockers: tuple[str, ...]
    certified_capacity: int


# level, min capacity, min floodlight lux, surfaces, min pitches, rooms
_LEVELS = (
    ("A", 5000, 500, ("grass", "hybrid"), 2, 4),
    ("B", 2000, 200, ("grass", "hybrid", "artificial"), 1, 4),
    ("C", 500, 100, ("grass", "hybrid", "artificial"), 1, 2),
    ("D", 100, 0, SURFACES, 1, 2),
    ("E", 0, 0, SURFACES, 1, 0),
)


def _level_blockers(facts: VenueFacts, level_row: tuple) -> tuple[str, ...]:
    """Every requirement of one level the venue fails, with numbers."""
    level, min_capacity, min_lux, surfaces, min_pitches, min_rooms = level_row
    return tuple(blocker for blocker in (
        f"capacity:{facts.facts_capacity}/{min_capacity}"
        if facts.facts_capacity < min_capacity else "",
        f"floodlights:{facts.facts_floodlight_lux}/{min_lux}lux"
        if facts.facts_floodlight_lux < min_lux else "",
        f"surface:{facts.facts_surface}_not_for_{level}"
        if facts.facts_surface not in surfaces else "",
        f"pitches:{facts.facts_pitches}/{min_pitches}"
        if facts.facts_pitches < min_pitches else "",
        f"changing_rooms:{facts.facts_changing_rooms}/{min_rooms}"
        if facts.facts_changing_rooms < min_rooms else "") if blocker)


def certify_venue(facts: VenueFacts) -> Certification:
    """Highest certification level the venue's facts support.

    Level E is the floor every venue with a pitch holds, so the
    judgement always answers; the blockers named are for the level
    immediately above the one certified, the remedial target.
    """
    _venue_bad(facts.facts_capacity < 0, "venue_capacity_negative",
               "venue capacity must not be negative")
    _venue_bad(not 0 <= facts.facts_floodlight_lux <= 5000,
               "venue_floodlight_lux", "floodlight lux must lie in 0..5000")
    _venue_bad(facts.facts_surface not in SURFACES, "venue_surface",
               f"venue surface must be one of {SURFACES}")
    _venue_bad(not 1 <= facts.facts_pitches <= 50, "venue_pitches_range",
               "venue pitches must lie in 1..50")
    _venue_bad(not 0 <= facts.facts_changing_rooms <= 40,
               "venue_changing_rooms", "changing rooms must lie in 0..40")
    held_index = next(index for index, level_row in enumerate(_LEVELS)
                      if not _level_blockers(facts, level_row))
    next_row = _LEVELS[held_index - 1] if held_index else None
    return Certification(
        certified_level=_LEVELS[held_index][0],
        certified_next_level=next_row[0] if next_row else None,
        certified_next_blockers=(_level_blockers(facts, next_row)
                                 if next_row else ()),
        certified_capacity=facts.facts_capacity)
