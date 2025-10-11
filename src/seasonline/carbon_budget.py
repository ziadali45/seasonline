"""Season carbon budget by declared source category.

Emissions are budgeted per source (energy, travel, catering,
waste) so an overrun in travel cannot be hidden by savings
in waste; the board states each source against its budget
and the season total against the sum, in exact kilograms.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("CarbonBoard", "CarbonLine", "CarbonSource", "carbon_board")


class CarbonSource(NamedTuple):
    """Declared emissions and budget for one source."""

    carbon_source: str
    carbon_budget_kg: int
    carbon_actual_kg: int


class CarbonLine(NamedTuple):
    """Budget verdict for one emission source."""

    carbon_line_source: str
    carbon_line_used_bp: int
    carbon_line_overrun_kg: int
    carbon_line_verdict: str


class CarbonBoard(NamedTuple):
    """All sources with overrun count and totals."""

    carbon_lines: tuple[CarbonLine, ...]
    carbon_overrun_sources: int
    carbon_total_budget_kg: int
    carbon_total_actual_kg: int
    carbon_verdict: str


def carbon_board(sources: Sequence[CarbonSource]) -> CarbonBoard:
    """Emissions against budget, per source and total."""
    refuse_empty(sources, "carbon_no_sources",
                 "no emission sources declared")
    lines: list[CarbonLine] = []
    overruns = budget_total = actual_total = 0
    for source in sources:
        refuse_negative("carbon_count_negative",
                        f"source {source.carbon_source!r}",
                        source.carbon_budget_kg, source.carbon_actual_kg)
        overrun = max(0, source.carbon_actual_kg - source.carbon_budget_kg)
        verdict = "over_budget" if overrun else "within_budget"
        overruns += verdict == "over_budget"
        budget_total += source.carbon_budget_kg
        actual_total += source.carbon_actual_kg
        lines.append(CarbonLine(
            source.carbon_source,
            basis_points_of(source.carbon_actual_kg,
                            source.carbon_budget_kg),
            overrun, verdict))
    lines.sort(key=lambda line: -line.carbon_line_used_bp)
    verdict = ("season_over_budget" if actual_total > budget_total
               else "season_within_budget")
    return CarbonBoard(tuple(lines), overruns, budget_total,
                       actual_total, verdict)
