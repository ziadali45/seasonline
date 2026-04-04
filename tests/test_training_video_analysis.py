"""Video analysis session delivery against plan board."""

from seasonline.training_video_analysis import (
    VideoanalysisRow,
    videoanalysis_board,
    videoanalysis_summary,
)
from tests.factories import board_refusals


def test_videoanalysis_rates_binding_and_summary() -> None:
    board = videoanalysis_board((
        VideoanalysisRow("upper tier", 26, 23),
        VideoanalysisRow("lower tier", 20, 22),
        VideoanalysisRow("hospitality tier", 14, 14),
    ))
    assert [line.videoanalysis_line_rate_bp
            for line in board.videoanalysis_lines] == [8846, 11000, 10000]
    assert [line.videoanalysis_line_verdict
            for line in board.videoanalysis_lines] == [
        'videoanalysis_missed',
        'videoanalysis_partial',
        'videoanalysis_delivered']
    assert board.videoanalysis_binding == "lower tier"
    assert board.videoanalysis_overall_bp == 9833
    assert board.videoanalysis_total_variance == -1
    summary = videoanalysis_summary(board)
    assert summary.videoanalysis_summary_verdict == "videoanalysis_summary_watch"
    assert summary.videoanalysis_summary_binding == "lower tier"
    assert summary.videoanalysis_summary_overall_bp == 9833


def test_videoanalysis_refusals() -> None:
    board_refusals("videoanalysis", videoanalysis_board, VideoanalysisRow)
