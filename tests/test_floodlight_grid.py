"""Floodlight uniformity board."""

from seasonline.errors import InputError
from seasonline.floodlight_grid import lux_board
from tests.factories import refused


def test_lux_uniform_grid() -> None:
    board = lux_board([800, 820, 780, 810], min_average_lux=750,
                      min_single_lux=500)
    assert board.lux_minimum == 780 and board.lux_maximum == 820
    assert board.lux_average_bp == 8025000
    assert board.lux_uniformity_bp == 9719
    assert board.lux_verdict == "uniform"


def test_lux_dark_corner_fails_uniformity() -> None:
    board = lux_board([900, 900, 900, 300], min_average_lux=700,
                      min_single_lux=500)
    assert board.lux_uniformity_bp == 4000
    assert board.lux_below_minimum == 1
    assert board.lux_verdict == "uniformity_low"
    dim = lux_board([400, 420], min_average_lux=750)
    assert dim.lux_verdict == "average_below_minimum"


def test_lux_refusals() -> None:
    with refused("lux_no_readings", InputError):
        lux_board([], min_average_lux=750)
    with refused("lux_reading_negative", InputError):
        lux_board([800, -1], min_average_lux=750)
