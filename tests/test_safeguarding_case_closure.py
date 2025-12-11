"""Safeguarding case closure by category board."""

from seasonline.safeguarding_case_closure import (
    CaseclosureRow,
    caseclosure_board,
    caseclosure_summary,
)
from tests.factories import refusal_batch


def test_caseclosure_rates_binding_and_summary() -> None:
    board = caseclosure_board((
        CaseclosureRow("low level concerns", 80, 72),
        CaseclosureRow("formal cases", 30, 21),
        CaseclosureRow("complex cases", 12, 7),
    ))
    assert [line.caseclosure_line_rate_bp
            for line in board.caseclosure_lines] == [9000, 7000, 5833]
    assert [line.caseclosure_line_verdict
            for line in board.caseclosure_lines] == [
        'caseclosure_closing',
        'caseclosure_slow',
        'caseclosure_slow']
    assert board.caseclosure_binding == "formal cases"
    assert board.caseclosure_overall_bp == 875
    assert board.caseclosure_total_shortfall == 22
    summary = caseclosure_summary(board)
    assert summary.caseclosure_summary_verdict == "caseclosure_summary_watch"
    assert summary.caseclosure_summary_binding == "formal cases"
    assert summary.caseclosure_summary_overall_bp == 875


def test_caseclosure_refusals() -> None:
    with refusal_batch("caseclosure_refusals") as case:
        case("caseclosure_no_rows", lambda: caseclosure_board(()))
        case("caseclosure_count_negative",
             lambda: caseclosure_board((CaseclosureRow("probe", -1, 0),)))
        case("caseclosure_floor_range",
             lambda: caseclosure_board((CaseclosureRow("probe", 10, 5),),
                                    caseclosure_floor_bp=10001))
