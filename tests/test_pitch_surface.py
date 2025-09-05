"""Pitch surface board."""

from seasonline.errors import InputError
from seasonline.pitch_surface import PitchReading, pitch_board
from tests.factories import assert_refusals

BANDS = {"max_hardness": 120, "min_moisture_bp": 1500,
         "max_moisture_bp": 3500}


def test_pitch_playable_and_extremes() -> None:
    board = pitch_board([
        PitchReading("centre", 90, 2200),
        PitchReading("north goal", 110, 1900),
        PitchReading("south goal", 95, 2600),
    ], **BANDS)
    assert board.pitch_hardest_point == "north goal"
    assert board.pitch_hardest == 110
    assert board.pitch_driest_bp == 1900
    assert board.pitch_wettest_bp == 2600
    assert board.pitch_out_of_band == 0
    assert board.pitch_verdict == "playable"


def test_pitch_too_hard_and_moisture() -> None:
    hard = pitch_board([PitchReading("centre", 140, 2200)], **BANDS)
    assert hard.pitch_verdict == "too_hard"
    dry = pitch_board([PitchReading("centre", 90, 900)], **BANDS)
    assert dry.pitch_verdict == "moisture_out_of_band"
    assert dry.pitch_out_of_band == 1


def test_pitch_refusals() -> None:
    assert_refusals([
        ("pitch_no_readings", lambda: pitch_board([], **BANDS)),
        ("pitch_moisture_band_inverted",
         lambda: pitch_board(
             [PitchReading('centre', 90, 2200)], max_hardness=120, min_moisture_bp=3500,
             max_moisture_bp=1500)),
    ], InputError)
