"""Fan membership board."""

from seasonline.errors import InputError
from seasonline.fan_membership import MembershipTier, membership_board
from tests.factories import assert_refusals


def test_membership_churn_and_value_at_risk() -> None:
    board = membership_board([
        MembershipTier("standard", 10000, 800, 1200, 5000),
        MembershipTier("premium", 2000, 500, 300, 20000),
        MembershipTier("junior", 5000, 250, 600, 1500),
    ])
    by_tier = {line.member_line_tier: line for line in board.member_lines}
    assert by_tier["standard"].member_line_churn_bp == 800
    assert by_tier["standard"].member_line_verdict == "stable"
    assert by_tier["premium"].member_line_churn_bp == 2500
    assert by_tier["premium"].member_line_verdict == "high_churn"
    assert by_tier["premium"].member_line_value_at_risk_cents == 10000000
    assert board.member_value_at_risk_cents == 14375000
    assert board.member_net_change == 550


def test_membership_refusals() -> None:
    assert_refusals([
        ("membership_no_tiers", lambda: membership_board([])),
        ("membership_count_negative",
         lambda: membership_board([MembershipTier("standard", -1, 0, 0, 1)])),
    ], InputError)
