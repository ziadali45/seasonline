"""Vaccination record currency against plan board."""

from seasonline.medical_vaccination_records import (
    VaccinerecordRow,
    vaccinerecord_board,
    vaccinerecord_summary,
)
from tests.factories import refusal_batch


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
    with refusal_batch("vaccinerecord_refusals") as case:
        case("vaccinerecord_no_rows", lambda: vaccinerecord_board(()))
        case("vaccinerecord_count_negative",
             lambda: vaccinerecord_board((VaccinerecordRow("probe", -1, 0),)))
        case("vaccinerecord_floor_range",
             lambda: vaccinerecord_board((VaccinerecordRow("probe", 10, 5),),
                                    vaccinerecord_floor_bp=10001))
