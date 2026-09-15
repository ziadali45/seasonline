"""Finals hospitality cover fill by lounge board."""

from seasonline.finals_hospitality_covers import (
    CoverfillRow,
    coverfill_board,
    coverfill_summary,
)
from tests.factories import board_refusals


def test_coverfill_rates_binding_and_summary() -> None:
    board = coverfill_board((
        CoverfillRow("directors lounge", 120, 110),
        CoverfillRow("sponsors lounge", 300, 210),
        CoverfillRow("media lounge", 150, 135),
    ))
    assert [line.coverfill_line_rate_bp for line in board.coverfill_lines] == [9166, 7000, 9000]
    assert [line.coverfill_line_verdict
            for line in board.coverfill_lines] == [
        'coverfill_full',
        'coverfill_quiet',
        'coverfill_full']
    assert board.coverfill_binding == "directors lounge"
    assert board.coverfill_overall_bp == 7982
    assert board.coverfill_total_spare == 115
    summary = coverfill_summary(board)
    assert summary.coverfill_summary_verdict == "coverfill_summary_watch"
    assert summary.coverfill_summary_binding == "directors lounge"
    assert summary.coverfill_summary_overall_bp == 7982


def test_coverfill_refusals() -> None:
    board_refusals("coverfill", coverfill_board, CoverfillRow)
