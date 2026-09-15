"""Accessible provision against declared crowd ratios.

Wheelchair bays, accessible toilets and hearing loops scale
with crowd at declared ratios; provision is judged per item
because surplus bays do not compensate a missing loop.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _access_bad
from seasonline.errors import refuse_negative

__all__ = ("AccessibilityBoard", "AccessibilityRequirement", "accessibility_board")


class AccessibilityRequirement(NamedTuple):
    """Declared provision: one unit per this many spectators."""

    accessibility_bay_per: int
    accessibility_toilet_per: int
    accessibility_min_bays: int


class AccessibilityBoard(NamedTuple):
    """Required vs present accessible provision."""

    accessibility_crowd: int
    accessibility_bays_needed: int
    accessibility_bays_short: int
    accessibility_toilets_needed: int
    accessibility_toilets_short: int
    accessibility_hearing_loop: bool
    accessibility_verdict: str


def accessibility_board(*, crowd: int, wheelchair_bays: int,
                 accessible_toilets: int, hearing_loop: bool,
                 requirement: AccessibilityRequirement) -> AccessibilityBoard:
    """Accessible provision shortfalls for one crowd."""
    refuse_negative("accessibility_count_negative", "accessible provision",
                    crowd, wheelchair_bays, accessible_toilets)
    _access_bad(requirement.accessibility_bay_per <= 0
                or requirement.accessibility_toilet_per <= 0,
                "accessibility_ratio_not_positive",
                "accessible provision ratios must be positive")
    bays_needed = max(requirement.accessibility_min_bays,
                      -(-crowd // requirement.accessibility_bay_per) if crowd else 0)
    toilets_needed = -(-crowd // requirement.accessibility_toilet_per) if crowd else 0
    bays_short = max(0, bays_needed - wheelchair_bays)
    toilets_short = max(0, toilets_needed - accessible_toilets)
    verdict = ("hearing_loop_missing" if not hearing_loop
               else "provision_short" if bays_short or toilets_short
               else "provided")
    return AccessibilityBoard(crowd, bays_needed, bays_short, toilets_needed,
                       toilets_short, hearing_loop, verdict)
