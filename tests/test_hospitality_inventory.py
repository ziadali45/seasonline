"""Hospitality inventory board."""

from seasonline.errors import InputError
from seasonline.hospitality_inventory import HospitalityUnit, hospitality_board
from tests.factories import assert_refusals


def test_hospitality_occupancy_and_unsold_value() -> None:
    board = hospitality_board([
        HospitalityUnit("executive boxes", 20, 20, 500000),
        HospitalityUnit("club seats", 500, 300, 20000),
        HospitalityUnit("lounge passes", 200, 180, 5000),
    ])
    by_unit = {line.hospitality_line_unit: line
               for line in board.hospitality_lines}
    assert by_unit["executive boxes"].hospitality_line_verdict == "sold_out"
    assert by_unit["club seats"].hospitality_line_occupancy_bp == 6000
    assert by_unit["club seats"].hospitality_line_verdict == "soft"
    assert by_unit["club seats"].hospitality_line_unsold_value_cents == 4000000
    assert by_unit["lounge passes"].hospitality_line_verdict == "healthy"
    assert board.hospitality_unsold_value_cents == 4100000
    assert board.hospitality_occupancy_bp == 6944


def test_hospitality_refusals() -> None:
    assert_refusals([
        ("hospitality_no_units", lambda: hospitality_board([])),
        ("hospitality_oversold",
         lambda: hospitality_board([HospitalityUnit("boxes", 10, 11, 100)])),
        ("hospitality_count_negative",
         lambda: hospitality_board([HospitalityUnit("boxes", -1, 0, 100)])),
    ], InputError)
