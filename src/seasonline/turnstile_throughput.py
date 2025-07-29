"""Turnstile throughput against arrival profile.

Gates must clear the declared arrival peak, not the average:
arrivals per fifteen-minute slice against turnstile flow,
with the worst slice and its queue stated exactly.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _gate_bad
from seasonline.errors import refuse_negative

__all__ = ("GateBoard", "GateSlice", "gate_board")


class GateSlice(NamedTuple):
    """Declared arrivals in one fifteen-minute slice."""

    gate_slice_label: str
    gate_arrivals: int


class GateBoard(NamedTuple):
    """Throughput verdict bound by the busiest slice."""

    gate_slices: int
    gate_total_arrivals: int
    gate_capacity_per_slice: int
    gate_worst_slice: str
    gate_worst_queue: int
    gate_verdict: str


def gate_board(slices: Sequence[GateSlice], *, turnstiles: int,
               flow_per_minute: int, slice_minutes: int = 15) -> GateBoard:
    """Arrival slices against declared turnstile flow."""
    _gate_bad(not slices, "gate_no_slices", "no arrival slices declared")
    _gate_bad(turnstiles <= 0 or flow_per_minute <= 0 or slice_minutes <= 0,
              "gate_flow_not_positive",
              "turnstiles, flow and slice length must be positive")
    capacity = turnstiles * flow_per_minute * slice_minutes
    worst_label, worst_queue = "", 0
    total = 0
    for gate_slice in slices:
        refuse_negative("gate_arrivals_negative",
                        f"slice {gate_slice.gate_slice_label!r}",
                        gate_slice.gate_arrivals)
        total += gate_slice.gate_arrivals
        queue = max(0, gate_slice.gate_arrivals - capacity)
        if queue >= worst_queue:
            worst_label, worst_queue = gate_slice.gate_slice_label, queue
    verdict = ("queues_form" if worst_queue
               else "at_capacity" if any(
                   gate_slice.gate_arrivals == capacity
                   for gate_slice in slices)
               else "flows")
    return GateBoard(len(slices), total, capacity, worst_label,
                     worst_queue, verdict)
