"""Vaccination record currency against plan board."""

from seasonline.medical_vaccination_records import (
    VaccinerecordRow,
    vaccinerecord_board,
    vaccinerecord_summary,
)
from tests.factories import board_refusals


def test_vaccinerecord_rates_binding_and_summary() -> None:
    board = vaccinerecord_board((
        VaccinerecordRow("matchday one", 17, 14),
        VaccinerecordRow("matchday two", 20, 22),
        VaccinerecordRow("matchday three", 11, 11),
    ))
    assert [line.vaccinerecord_line_rate_bp
            for line in board.vaccinerecord_lines] == [8235, 11000, 10000]
    assert [line.vaccinerecord_line_verdict
            for line in board.vaccinerecord_lines] == [
        'vaccinerecord_stale',
        'vaccinerecord_partial',
        'vaccinerecord_current']
    assert board.vaccinerecord_binding == "matchday two"
    assert board.vaccinerecord_overall_bp == 9791
    assert board.vaccinerecord_total_variance == -1
    summary = vaccinerecord_summary(board)
    assert summary.vaccinerecord_summary_verdict == "vaccinerecord_summary_watch"
    assert summary.vaccinerecord_summary_binding == "matchday two"
    assert summary.vaccinerecord_summary_overall_bp == 9791


def test_vaccinerecord_refusals() -> None:
    board_refusals("vaccinerecord", vaccinerecord_board, VaccinerecordRow)
