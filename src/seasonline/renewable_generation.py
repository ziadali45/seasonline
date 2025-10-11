"""On-site renewable generation against venue consumption.

Generation is judged on self-consumption first: exported
surplus is stated separately because a venue exporting at
noon and importing at floodlight time is not self-sufficient,
however good the annual net figure looks.  Capacity factor
is declared generation against nameplate potential.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("GenerationBoard", "GenerationLine", "GenerationVenue",
           "generation_board")


class GenerationVenue(NamedTuple):
    """Declared generation and consumption for one venue."""

    generation_venue: str
    generation_capacity_kw: int
    generation_generated_kwh: int
    generation_self_consumed_kwh: int
    generation_consumed_kwh: int
    generation_hours: int


class GenerationLine(NamedTuple):
    """Self-sufficiency verdict for one venue."""

    generation_line_venue: str
    generation_line_self_sufficiency_bp: int
    generation_line_exported_kwh: int
    generation_line_capacity_factor_bp: int
    generation_line_verdict: str


class GenerationBoard(NamedTuple):
    """All venues with total exported surplus."""

    generation_lines: tuple[GenerationLine, ...]
    generation_exported_kwh: int
    generation_self_sufficient: int


def generation_board(venues: Sequence[GenerationVenue], *,
                     min_self_sufficiency_bp: int = 3000) -> GenerationBoard:
    """Renewable self-consumption against venue demand."""
    refuse_empty(venues, "generation_no_venues", "no venues declared")
    lines: list[GenerationLine] = []
    exported_total = self_sufficient = 0
    for venue in venues:
        refuse_negative("generation_count_negative",
                        f"venue {venue.generation_venue!r}",
                        venue.generation_capacity_kw,
                        venue.generation_generated_kwh,
                        venue.generation_self_consumed_kwh,
                        venue.generation_consumed_kwh,
                        venue.generation_hours)
        exported = (venue.generation_generated_kwh
                    - venue.generation_self_consumed_kwh)
        self_bp = basis_points_of(venue.generation_self_consumed_kwh,
                                  venue.generation_consumed_kwh)
        potential = venue.generation_capacity_kw * venue.generation_hours
        factor_bp = basis_points_of(venue.generation_generated_kwh,
                                    potential)
        verdict = ("exporting_surplus"
                   if exported > venue.generation_self_consumed_kwh
                   else "self_sufficient"
                   if self_bp >= min_self_sufficiency_bp
                   else "low_self_consumption")
        self_sufficient += verdict == "self_sufficient"
        exported_total += max(0, exported)
        lines.append(GenerationLine(venue.generation_venue, self_bp,
                                    exported, factor_bp, verdict))
    lines.sort(key=lambda line: -line.generation_line_self_sufficiency_bp)
    return GenerationBoard(tuple(lines), exported_total, self_sufficient)
