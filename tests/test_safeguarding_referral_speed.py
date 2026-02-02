"""Safeguarding referral speed against target board."""

from seasonline.safeguarding_referral_speed import (
    ReferralclockRow,
    referralclock_board,
    referralclock_summary,
)
from tests.factories import refusal_batch


def test_referralclock_rates_binding_and_summary() -> None:
    board = referralclock_board((
        ReferralclockRow("low level", 5, 3),
        ReferralclockRow("formal", 2, 3),
        ReferralclockRow("urgent", 1, 1),
    ))
    assert [line.referralclock_line_rate_bp
            for line in board.referralclock_lines] == [6000, 15000, 10000]
    assert [line.referralclock_line_verdict
            for line in board.referralclock_lines] == [
        'referralclock_fast',
        'referralclock_slow',
        'referralclock_prompt']
    assert board.referralclock_binding == "formal"
    assert board.referralclock_overall_bp == 8750
    assert board.referralclock_total_variance == -1
    summary = referralclock_summary(board)
    assert summary.referralclock_summary_verdict == "referralclock_summary_watch"
    assert summary.referralclock_summary_binding == "formal"
    assert summary.referralclock_summary_overall_bp == 8750


def test_referralclock_refusals() -> None:
    with refusal_batch("referralclock_refusals") as case:
        case("referralclock_no_rows", lambda: referralclock_board(()))
        case("referralclock_count_negative",
             lambda: referralclock_board((ReferralclockRow("probe", -1, 0),)))
        case("referralclock_floor_range",
             lambda: referralclock_board((ReferralclockRow("probe", 10, 5),),
                                    referralclock_floor_bp=10001))
