"""Matchday medical cover against crowd-declared minima.

Cover scales with crowd: declared ratios for first aiders,
paramedics and ambulances, plus a named medical room rule.
The board states each shortfall in heads/vehicles so a venue
cannot pass on aggregate staff while missing an ambulance.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _medical_bad
from seasonline.errors import refuse_negative

__all__ = ("MedicalBoard", "MedicalRequirement", "medical_board")


class MedicalRequirement(NamedTuple):
    """Declared cover ratios: one unit per this many spectators."""

    medical_first_aider_per: int
    medical_paramedic_per: int
    medical_ambulance_per: int
    medical_room_required_from: int


class MedicalBoard(NamedTuple):
    """Required vs present cover for one crowd size."""

    medical_crowd: int
    medical_first_aiders_needed: int
    medical_first_aiders_short: int
    medical_paramedics_needed: int
    medical_paramedics_short: int
    medical_ambulances_needed: int
    medical_ambulances_short: int
    medical_room_required: bool
    medical_verdict: str


def _needed(crowd: int, per: int) -> int:
    return -(-crowd // per) if crowd else 0


def medical_board(*, crowd: int, first_aiders: int, paramedics: int,
                  ambulances: int, medical_room: bool,
                  requirement: MedicalRequirement) -> MedicalBoard:
    """Cover shortfalls for one declared crowd and provision."""
    refuse_negative("medical_count_negative", "medical cover",
                    crowd, first_aiders, paramedics, ambulances)
    _medical_bad(min(requirement.medical_first_aider_per,
                     requirement.medical_paramedic_per,
                     requirement.medical_ambulance_per) <= 0,
                 "medical_ratio_not_positive",
                 "medical cover ratios must be positive")
    aiders_needed = _needed(crowd, requirement.medical_first_aider_per)
    medics_needed = _needed(crowd, requirement.medical_paramedic_per)
    ambulances_needed = _needed(crowd, requirement.medical_ambulance_per)
    room_required = crowd >= requirement.medical_room_required_from
    shorts = (max(0, aiders_needed - first_aiders),
              max(0, medics_needed - paramedics),
              max(0, ambulances_needed - ambulances))
    verdict = ("room_missing" if room_required and not medical_room
               else "cover_short" if any(shorts) else "covered")
    return MedicalBoard(crowd, aiders_needed, shorts[0], medics_needed,
                        shorts[1], ambulances_needed, shorts[2],
                        room_required, verdict)
