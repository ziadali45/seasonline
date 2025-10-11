"""Accessible provision against declared crowd ratios.

Wheelchair bays, accessible toilets and hearing loops scale
with crowd at declared ratios; provision is judged per item
because surplus bays do not compensate a missing loop.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _access_bad
from seasonline.errors import refuse_negative

__all__ = ("AccessBoard", "AccessRequirement", "access_board")


class AccessRequirement(NamedTuple):
    """Declared provision: one unit per this many spectators."""

    access_bay_per: int
    access_toilet_per: int
    access_min_bays: int


class AccessBoard(NamedTuple):
    """Required vs present accessible provision."""

    access_crowd: int
    access_bays_needed: int
    access_bays_short: int
    access_toilets_needed: int
    access_toilets_short: int
    access_hearing_loop: bool
    access_verdict: str


def access_board(*, crowd: int, wheelchair_bays: int,
                 accessible_toilets: int, hearing_loop: bool,
                 requirement: AccessRequirement) -> AccessBoard:
    """Accessible provision shortfalls for one crowd."""
    refuse_negative("access_count_negative", "accessible provision",
                    crowd, wheelchair_bays, accessible_toilets)
    _access_bad(requirement.access_bay_per <= 0
                or requirement.access_toilet_per <= 0,
                "access_ratio_not_positive",
                "accessible provision ratios must be positive")
    bays_needed = max(requirement.access_min_bays,
                      -(-crowd // requirement.access_bay_per) if crowd else 0)
    toilets_needed = -(-crowd // requirement.access_toilet_per) if crowd else 0
    bays_short = max(0, bays_needed - wheelchair_bays)
    toilets_short = max(0, toilets_needed - accessible_toilets)
    verdict = ("hearing_loop_missing" if not hearing_loop
               else "provision_short" if bays_short or toilets_short
               else "provided")
    return AccessBoard(crowd, bays_needed, bays_short, toilets_needed,
                       toilets_short, hearing_loop, verdict)
