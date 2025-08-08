"""Safety-derated capacity from declared stand factors.

Nominal capacity is not safe capacity: each stand declares a
derating in basis points for sightlines, gangways or barrier
condition, and the board states the derated total with the
binding stand's lost seats named.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _derate_bad
from seasonline.money import basis_points_of, percent_cents

__all__ = ("DeratingBoard", "DeratingLine", "DeratingStand", "derating_board")


class DeratingStand(NamedTuple):
    """One stand's nominal capacity and declared derating."""

    derate_stand: str
    derate_nominal: int
    derate_bp: int
    derate_reason: str


class DeratingLine(NamedTuple):
    """One stand's derated capacity."""

    derate_line_stand: str
    derate_line_nominal: int
    derate_line_safe: int
    derate_line_lost: int
    derate_line_reason: str


class DeratingBoard(NamedTuple):
    """Whole-ground derated capacity picture."""

    derate_lines: tuple[DeratingLine, ...]
    derate_nominal_total: int
    derate_safe_total: int
    derate_lost_total: int
    derate_safe_share_bp: int


def derating_board(stands: Sequence[DeratingStand]) -> DeratingBoard:
    """Safe capacity per stand after declared derating."""
    refuse_empty(stands, "derating_no_stands", "no stands declared")
    lines: list[DeratingLine] = []
    for stand in stands:
        refuse_negative("derating_count_negative",
                        f"stand {stand.derate_stand!r}", stand.derate_nominal)
        _derate_bad(not 0 <= stand.derate_bp <= 10000,
                    "derating_bp_out_of_range",
                    f"stand {stand.derate_stand!r} derating out of range")
        lost = percent_cents(stand.derate_nominal, stand.derate_bp)
        lines.append(DeratingLine(stand.derate_stand, stand.derate_nominal,
                                  stand.derate_nominal - lost, lost,
                                  stand.derate_reason))
    nominal = sum(line.derate_line_nominal for line in lines)
    safe = sum(line.derate_line_safe for line in lines)
    lines.sort(key=lambda line: -line.derate_line_lost)
    return DeratingBoard(tuple(lines), nominal, safe, nominal - safe,
                         basis_points_of(safe, nominal))
