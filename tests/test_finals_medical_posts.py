"""Finals medical post fill by zone board."""

from seasonline.finals_medical_posts import MedicfillRow, medicfill_board, medicfill_summary
from tests.factories import refusal_batch


def test_medicfill_rates_binding_and_summary() -> None:
    board = medicfill_board((
        MedicfillRow("pitch side", 12, 12),
        MedicfillRow("concourse", 20, 17),
        MedicfillRow("car parks", 8, 8),
    ))
    assert [line.medicfill_line_rate_bp for line in board.medicfill_lines] == [10000, 8500, 10000]
    assert [line.medicfill_line_verdict
            for line in board.medicfill_lines] == [
        'medicfill_covered',
        'medicfill_thin',
        'medicfill_covered']
    assert board.medicfill_binding == "pitch side"
    assert board.medicfill_overall_bp == 9250
    assert board.medicfill_total_spare == 3
    summary = medicfill_summary(board)
    assert summary.medicfill_summary_verdict == "medicfill_summary_watch"
    assert summary.medicfill_summary_binding == "pitch side"
    assert summary.medicfill_summary_overall_bp == 9250


def test_medicfill_refusals() -> None:
    with refusal_batch("medicfill_refusals") as case:
        case("medicfill_no_rows", lambda: medicfill_board(()))
        case("medicfill_count_negative",
             lambda: medicfill_board((MedicfillRow("probe", -1, 0),)))
        case("medicfill_floor_range",
             lambda: medicfill_board((MedicfillRow("probe", 10, 5),),
                                    medicfill_floor_bp=10001))
