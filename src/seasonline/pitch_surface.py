"""Pitch surface hardness and moisture safety bands.

Declared Clegg-style hardness readings and moisture share are
judged against declared bands per reading point; a pitch is
only as safe as its hardest, driest patch, so extremes bind
rather than averages.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _pitch_bad
from seasonline.errors import refuse_negative

__all__ = ("PitchBoard", "PitchReading", "pitch_board")


class PitchReading(NamedTuple):
    """One declared surface reading point."""

    pitch_point: str
    pitch_hardness: int
    pitch_moisture_bp: int


class PitchBoard(NamedTuple):
    """Surface verdict bound by the extreme readings."""

    pitch_points: int
    pitch_hardest_point: str
    pitch_hardest: int
    pitch_driest_bp: int
    pitch_wettest_bp: int
    pitch_out_of_band: int
    pitch_verdict: str


def pitch_board(readings: Sequence[PitchReading], *,
                max_hardness: int, min_moisture_bp: int,
                max_moisture_bp: int) -> PitchBoard:
    """Hardness/moisture bands judged at the extremes."""
    _pitch_bad(not readings, "pitch_no_readings",
               "no surface readings declared")
    _pitch_bad(min_moisture_bp > max_moisture_bp,
               "pitch_moisture_band_inverted",
               "moisture band minimum sits above its maximum")
    for reading in readings:
        refuse_negative("pitch_reading_negative",
                        f"point {reading.pitch_point!r}",
                        reading.pitch_hardness, reading.pitch_moisture_bp)
    hardest = max(readings, key=lambda reading: reading.pitch_hardness)
    out_of_band = sum(
        1 for reading in readings
        if reading.pitch_hardness > max_hardness
        or not min_moisture_bp <= reading.pitch_moisture_bp <= max_moisture_bp)
    verdict = ("too_hard" if hardest.pitch_hardness > max_hardness
               else "moisture_out_of_band" if out_of_band
               else "playable")
    return PitchBoard(
        len(readings), hardest.pitch_point, hardest.pitch_hardness,
        min(reading.pitch_moisture_bp for reading in readings),
        max(reading.pitch_moisture_bp for reading in readings),
        out_of_band, verdict)
