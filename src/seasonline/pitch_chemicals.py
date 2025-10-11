"""Pitch chemical use: fertiliser and pesticide per pitch.

Grounds chemicals are judged per pitch against declared
season caps, with buffer-zone compliance beside watercourses
stated separately: a pitch inside its cap but sprayed inside
the buffer still fails, because runoff does not average.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("ChemicalBoard", "ChemicalLine", "ChemicalPitch",
           "chemical_board")


class ChemicalPitch(NamedTuple):
    """Declared chemical use for one pitch."""

    chemical_pitch: str
    chemical_fertiliser_kg: int
    chemical_pesticide_litres_bp: int
    chemical_buffer_respected: bool
    chemical_applications: int


class ChemicalLine(NamedTuple):
    """Chemical verdict for one pitch."""

    chemical_line_pitch: str
    chemical_line_fertiliser_kg: int
    chemical_line_verdict: str


class ChemicalBoard(NamedTuple):
    """All pitches with breaches and totals."""

    chemical_lines: tuple[ChemicalLine, ...]
    chemical_breaches: int
    chemical_total_fertiliser_kg: int


def chemical_board(pitches: Sequence[ChemicalPitch], *,
                   max_fertiliser_kg: int = 400,
                   max_pesticide_litres_bp: int = 5000) -> ChemicalBoard:
    """Pitch chemical use against declared caps."""
    refuse_empty(pitches, "chemical_no_pitches",
                 "no pitches declared")
    refuse_negative("chemical_cap_negative", "chemical cap",
                    max_fertiliser_kg, max_pesticide_litres_bp)
    lines: list[ChemicalLine] = []
    breaches = fertiliser_total = 0
    for pitch in pitches:
        refuse_negative("chemical_count_negative",
                        f"pitch {pitch.chemical_pitch!r}",
                        pitch.chemical_fertiliser_kg,
                        pitch.chemical_pesticide_litres_bp,
                        pitch.chemical_applications)
        verdict = ("buffer_breached" if not pitch.chemical_buffer_respected
                   else "fertiliser_over_cap"
                   if pitch.chemical_fertiliser_kg > max_fertiliser_kg
                   else "pesticide_over_cap"
                   if pitch.chemical_pesticide_litres_bp
                   > max_pesticide_litres_bp
                   else "within_caps")
        breaches += verdict != "within_caps"
        fertiliser_total += pitch.chemical_fertiliser_kg
        lines.append(ChemicalLine(pitch.chemical_pitch,
                                  pitch.chemical_fertiliser_kg,
                                  verdict))
    lines.sort(key=lambda line: -line.chemical_line_fertiliser_kg)
    return ChemicalBoard(tuple(lines), breaches, fertiliser_total)
