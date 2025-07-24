"""Barrier load board."""

from seasonline.barrier_load import BarrierRun, barrier_board
from seasonline.errors import InputError
from tests.factories import refused


def test_barrier_load_verdicts() -> None:
    board = barrier_board([
        BarrierRun("North front", 50, 400, 10),
        BarrierRun("South front", 40, 460, 10),
        BarrierRun("East front", 30, 285, 10),
    ])
    by_name = {line.barrier_line_name: line for line in board.barrier_lines}
    assert by_name["North front"].barrier_line_load_bp == 8000
    assert by_name["North front"].barrier_line_verdict == "within_rating"
    assert by_name["South front"].barrier_line_excess_people == 60
    assert by_name["South front"].barrier_line_verdict == "over_rated"
    assert by_name["East front"].barrier_line_verdict == "at_rated_limit"
    assert board.barrier_over_rated == 1
    assert board.barrier_lines[0].barrier_line_name == "South front"


def test_barrier_refusals() -> None:
    with refused("barrier_no_runs", InputError):
        barrier_board([])
    with refused("barrier_rating_not_positive", InputError):
        barrier_board([BarrierRun("North", 0, 100, 10)])
    with refused("barrier_count_negative", InputError):
        barrier_board([BarrierRun("North", 50, -1, 10)])
