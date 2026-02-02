"""Replay latency against production target board."""

from seasonline.broadcast_replay_latency import (
    ReplayclockRow,
    replayclock_board,
    replayclock_summary,
)
from tests.factories import refusal_batch


def test_replayclock_rates_binding_and_summary() -> None:
    board = replayclock_board((
        ReplayclockRow("goal replays", 20, 18),
        ReplayclockRow("incident replays", 30, 36),
        ReplayclockRow("tactical replays", 45, 45),
    ))
    assert [line.replayclock_line_rate_bp
            for line in board.replayclock_lines] == [9000, 12000, 10000]
    assert [line.replayclock_line_verdict
            for line in board.replayclock_lines] == [
        'replayclock_instant',
        'replayclock_lagging',
        'replayclock_ready']
    assert board.replayclock_binding == "incident replays"
    assert board.replayclock_overall_bp == 10421
    assert board.replayclock_total_variance == 4
    summary = replayclock_summary(board)
    assert summary.replayclock_summary_verdict == "replayclock_summary_strong"
    assert summary.replayclock_summary_binding == "incident replays"
    assert summary.replayclock_summary_overall_bp == 10421


def test_replayclock_refusals() -> None:
    with refusal_batch("replayclock_refusals") as case:
        case("replayclock_no_rows", lambda: replayclock_board(()))
        case("replayclock_count_negative",
             lambda: replayclock_board((ReplayclockRow("probe", -1, 0),)))
        case("replayclock_floor_range",
             lambda: replayclock_board((ReplayclockRow("probe", 10, 5),),
                                    replayclock_floor_bp=10001))
