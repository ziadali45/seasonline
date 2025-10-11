"""Kit supply: squad kit requirements against stock.

Each squad declares kit sets needed per size; stock is
judged per size so a surplus of large cannot mask a shortage
of medium before matchday.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("KitBoard", "KitLine", "KitSize", "kit_board")


class KitSize(NamedTuple):
    """Declared kit requirement and stock for one size."""

    kit_size: str
    kit_needed: int
    kit_in_stock: int
    kit_on_order: int


class KitLine(NamedTuple):
    """Stock verdict for one kit size."""

    kit_line_size: str
    kit_line_shortfall: int
    kit_line_verdict: str


class KitBoard(NamedTuple):
    """All sizes with shortfall count."""

    kit_lines: tuple[KitLine, ...]
    kit_sizes_short: int


def kit_board(sizes: Sequence[KitSize]) -> KitBoard:
    """Kit stock against declared need, per size."""
    refuse_empty(sizes, "kit_no_sizes", "no kit sizes declared")
    lines: list[KitLine] = []
    short = 0
    for size in sizes:
        refuse_negative("kit_count_negative", f"size {size.kit_size!r}",
                        size.kit_needed, size.kit_in_stock,
                        size.kit_on_order)
        shortfall = max(0, size.kit_needed - size.kit_in_stock)
        verdict = ("covered" if not shortfall
                   else "covered_by_order"
                   if shortfall <= size.kit_on_order
                   else "short")
        short += verdict == "short"
        lines.append(KitLine(size.kit_size, shortfall, verdict))
    lines.sort(key=lambda line: -line.kit_line_shortfall)
    return KitBoard(tuple(lines), short)
