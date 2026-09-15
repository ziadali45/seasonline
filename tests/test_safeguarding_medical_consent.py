"""Medical consent currency by squad board."""

from seasonline.safeguarding_medical_consent import (
    ConsentcoverRow,
    consentcover_board,
    consentcover_summary,
)
from tests.factories import board_refusals


def test_consentcover_rates_binding_and_summary() -> None:
    board = consentcover_board((
        ConsentcoverRow("under sixteen", 60, 60),
        ConsentcoverRow("under eighteen", 55, 52),
        ConsentcoverRow("under twenty one", 40, 40),
    ))
    assert [line.consentcover_line_rate_bp
            for line in board.consentcover_lines] == [10000, 9454, 10000]
    assert [line.consentcover_line_verdict
            for line in board.consentcover_lines] == [
        'consentcover_current',
        'consentcover_expiring',
        'consentcover_current']
    assert board.consentcover_binding == "under eighteen"
    assert board.consentcover_overall_bp == 9806
    assert board.consentcover_total_failed == 3
    summary = consentcover_summary(board)
    assert summary.consentcover_summary_verdict == "consentcover_summary_strong"
    assert summary.consentcover_summary_binding == "under eighteen"
    assert summary.consentcover_summary_overall_bp == 9806


def test_consentcover_refusals() -> None:
    board_refusals("consentcover", consentcover_board, ConsentcoverRow)
