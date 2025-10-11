"""Stadium egress flow against declared exit capacity.

Evacuation time is crowd divided by total exit flow, judged
per stand because one narrow exit cannot borrow width from
another stand's gate.  Flow rates are declared per exit;
the board names the binding stand and its exact shortfall.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _egress_bad

__all__ = ("EgressBoard", "EgressLine", "StandFact", "egress_board")


class StandFact(NamedTuple):
    """One stand: crowd, exits and declared flow per exit."""

    stand_name: str
    stand_crowd: int
    stand_exits: int
    stand_flow_per_minute: int


class EgressLine(NamedTuple):
    """Evacuation verdict for one stand."""

    egress_line_stand: str
    egress_line_crowd: int
    egress_line_minutes_bp: int
    egress_line_verdict: str


class EgressBoard(NamedTuple):
    """All stands with the binding (slowest) stand named."""

    egress_lines: tuple[EgressLine, ...]
    egress_binding_stand: str
    egress_over_limit: int


def egress_board(stands: Sequence[StandFact], *,
                 max_minutes: int = 8) -> EgressBoard:
    """Evacuation minutes per stand against the declared limit."""
    refuse_empty(stands, "egress_no_stands", "no stands declared")
    _egress_bad(max_minutes <= 0, "egress_limit_not_positive",
                "egress minute limit must be positive")
    lines: list[EgressLine] = []
    over = 0
    for stand in stands:
        refuse_negative("egress_count_negative", f"stand {stand.stand_name!r}",
                        stand.stand_crowd, stand.stand_exits,
                        stand.stand_flow_per_minute)
        flow = stand.stand_exits * stand.stand_flow_per_minute
        minutes_bp = (stand.stand_crowd * 10000 // flow) if flow else 0
        verdict = ("no_exit_flow" if stand.stand_crowd and not flow
                   else "over_limit" if minutes_bp > max_minutes * 10000
                   else "within_limit")
        over += verdict != "within_limit"
        lines.append(EgressLine(stand.stand_name, stand.stand_crowd,
                                minutes_bp, verdict))
    lines.sort(key=lambda line: -line.egress_line_minutes_bp)
    return EgressBoard(tuple(lines), lines[0].egress_line_stand, over)
