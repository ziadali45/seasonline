"""Commercial rate card board."""

from seasonline.errors import InputError
from seasonline.rate_card import RateAsset, rate_board
from tests.factories import assert_refusals

ASSETS = (RateAsset("shirt front", 3000000),
          RateAsset("pitch boards", 2000000),
          RateAsset("programme", 500000))


def test_rate_bundle_pricing_exact() -> None:
    board = rate_board(ASSETS, discount_bp=1000)
    assert board.rate_gross_cents == 5500000
    assert board.rate_discount_cents == 550000
    assert board.rate_net_cents == 4950000
    assert board.rate_verdict == "within_authority"


def test_rate_discount_over_authority_named() -> None:
    board = rate_board(ASSETS, discount_bp=2500)
    assert board.rate_verdict == "discount_over_authority"
    assert board.rate_net_cents == 4125000


def test_rate_refusals() -> None:
    assert_refusals([
        ("rate_no_assets", lambda: rate_board([], discount_bp=0)),
        ("rate_discount_out_of_range",
         lambda: rate_board(ASSETS, discount_bp=10001)),
        ("rate_price_negative",
         lambda: rate_board([RateAsset("x", -1)], discount_bp=0)),
    ], InputError)
