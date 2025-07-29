"""Turnstile throughput board."""

from seasonline.errors import InputError
from seasonline.turnstile_throughput import GateSlice, gate_board
from tests.factories import refused


def test_gate_peak_slice_queues() -> None:
    board = gate_board([
        GateSlice("14:00", 900), GateSlice("14:15", 1600),
        GateSlice("14:30", 2400), GateSlice("14:45", 1100),
    ], turnstiles=10, flow_per_minute=10)
    assert board.gate_capacity_per_slice == 1500
    assert board.gate_total_arrivals == 6000
    assert board.gate_worst_slice == "14:30"
    assert board.gate_worst_queue == 900
    assert board.gate_verdict == "queues_form"


def test_gate_flows_and_refusals() -> None:
    board = gate_board([GateSlice("14:00", 1500)], turnstiles=10,
                       flow_per_minute=10)
    assert board.gate_verdict == "at_capacity"
    with refused("gate_no_slices", InputError):
        gate_board([], turnstiles=10, flow_per_minute=10)
    with refused("gate_flow_not_positive", InputError):
        gate_board([GateSlice("14:00", 1)], turnstiles=0, flow_per_minute=10)
    with refused("gate_arrivals_negative", InputError):
        gate_board([GateSlice("14:00", -1)], turnstiles=1, flow_per_minute=1)
