"""Broadcast camera position fit by gantry board."""

from seasonline.broadcast_camera_positions import (
    CamerafitRow,
    camerafit_board,
    camerafit_summary,
)
from tests.factories import board_refusals


def test_camerafit_rates_binding_and_summary() -> None:
    board = camerafit_board((
        CamerafitRow("main gantry", 16, 15),
        CamerafitRow("reverse gantry", 8, 6),
        CamerafitRow("pitch side", 12, 12),
    ))
    assert [line.camerafit_line_rate_bp
            for line in board.camerafit_lines] == [9375, 7500, 10000]
    assert [line.camerafit_line_verdict
            for line in board.camerafit_lines] == [
        'camerafit_fitted',
        'camerafit_cramped',
        'camerafit_fitted']
    assert board.camerafit_binding == "pitch side"
    assert board.camerafit_overall_bp == 9166
    assert board.camerafit_total_spare == 3
    summary = camerafit_summary(board)
    assert summary.camerafit_summary_verdict == "camerafit_summary_strong"
    assert summary.camerafit_summary_binding == "pitch side"
    assert summary.camerafit_summary_overall_bp == 9166


def test_camerafit_refusals() -> None:
    board_refusals("camerafit", camerafit_board, CamerafitRow)
