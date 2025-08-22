"""Sponsor activation delivery board."""

from seasonline.errors import InputError
from seasonline.sponsor_activation import ActivationAsset, activation_board
from tests.factories import assert_refusals


def test_activation_delivery_per_asset() -> None:
    board = activation_board([
        ActivationAsset("board minutes", 900, 720),
        ActivationAsset("social posts", 40, 48),
        ActivationAsset("player appearances", 6, 6),
    ])
    by_asset = {line.activation_line_asset: line
                for line in board.activation_lines}
    assert by_asset["board minutes"].activation_line_delivery_bp == 8000
    assert by_asset["board minutes"].activation_line_undelivered == 180
    assert by_asset["board minutes"].activation_line_verdict == "undelivered"
    assert by_asset["social posts"].activation_line_verdict == "over_delivered"
    assert by_asset["player appearances"].activation_line_verdict == "delivered"
    assert board.activation_short_types == 1


def test_activation_refusals() -> None:
    assert_refusals([
        ("activation_no_assets", lambda: activation_board([])),
        ("activation_count_negative",
         lambda: activation_board([ActivationAsset("posts", -1, 0)])),
    ], InputError)
