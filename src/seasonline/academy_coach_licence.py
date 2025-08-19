"""Academy coach licence levels against stage requirements.

Each stage declares a minimum licence level for its lead
coach; declared coaches are judged per stage, and a coach
below level is named with the exact levels short.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("CoachLicence", "LicenceBoard", "LicenceLine", "licence_board")


class CoachLicence(NamedTuple):
    """One stage's lead coach and declared licence levels."""

    licence_stage: str
    licence_coach: str
    licence_level: int
    licence_required_level: int


class LicenceLine(NamedTuple):
    """Licence verdict for one stage lead."""

    licence_line_stage: str
    licence_line_coach: str
    licence_line_levels_short: int
    licence_line_verdict: str


class LicenceBoard(NamedTuple):
    """All stages with under-licensed count."""

    licence_lines: tuple[LicenceLine, ...]
    licence_under: int


def licence_board(coaches: Sequence[CoachLicence]) -> LicenceBoard:
    """Lead-coach licence level against the stage requirement."""
    refuse_empty(coaches, "licence_no_coaches",
                 "no academy coaches declared")
    lines: list[LicenceLine] = []
    under = 0
    for coach in coaches:
        refuse_negative("licence_level_negative",
                        f"coach {coach.licence_coach!r}",
                        coach.licence_level, coach.licence_required_level)
        short = max(0, coach.licence_required_level - coach.licence_level)
        verdict = "under_licensed" if short else "licensed"
        under += verdict == "under_licensed"
        lines.append(LicenceLine(coach.licence_stage, coach.licence_coach,
                                 short, verdict))
    lines.sort(key=lambda line: -line.licence_line_levels_short)
    return LicenceBoard(tuple(lines), under)
