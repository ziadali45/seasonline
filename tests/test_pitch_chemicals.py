"""Pitch chemicals board."""

from seasonline.errors import InputError
from seasonline.pitch_chemicals import ChemicalPitch, chemical_board
from tests.factories import assert_refusals


def test_chemical_caps_and_buffer_judged() -> None:
    board = chemical_board([
        ChemicalPitch("main pitch", 350, 3000, True, 6),
        ChemicalPitch("training pitch 1", 450, 2000, True, 8),
        ChemicalPitch("training pitch 2", 300, 6500, True, 10),
        ChemicalPitch("academy pitch", 200, 1000, False, 4),
    ])
    by_pitch = {line.chemical_line_pitch: line
                for line in board.chemical_lines}
    assert by_pitch["main pitch"].chemical_line_verdict == "within_caps"
    assert by_pitch["training pitch 1"].chemical_line_verdict == (
        "fertiliser_over_cap")
    assert by_pitch["training pitch 2"].chemical_line_verdict == (
        "pesticide_over_cap")
    assert by_pitch["academy pitch"].chemical_line_verdict == (
        "buffer_breached")
    assert board.chemical_breaches == 3
    assert board.chemical_total_fertiliser_kg == 1300
    assert board.chemical_lines[0].chemical_line_pitch == "training pitch 1"


def test_chemical_caps_declared() -> None:
    board = chemical_board(
        [ChemicalPitch("main pitch", 450, 3000, True, 6)],
        max_fertiliser_kg=500)
    assert board.chemical_lines[0].chemical_line_verdict == "within_caps"
    assert board.chemical_breaches == 0


def test_chemical_refusals() -> None:
    assert_refusals([
        ("chemical_no_pitches", lambda: chemical_board([])),
        ("chemical_count_negative",
         lambda: chemical_board([ChemicalPitch("main", -1, 0, True, 1)])),
    ], InputError)
