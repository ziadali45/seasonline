"""Commercial rate card pricing with declared discounts.

Package price is the sum of declared asset rates less a
declared bundle discount in basis points; discount beyond
the declared authority cap is named, never silently applied.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _rate_bad
from seasonline.money import percent_cents

__all__ = ("RateAsset", "RateBoard", "rate_board")


class RateAsset(NamedTuple):
    """One rate-card asset and its asking price."""

    rate_asset: str
    rate_price_cents: int


class RateBoard(NamedTuple):
    """Priced package against discount authority."""

    rate_assets: int
    rate_gross_cents: int
    rate_discount_cents: int
    rate_net_cents: int
    rate_verdict: str


def rate_board(assets: Sequence[RateAsset], *, discount_bp: int,
               authority_cap_bp: int = 1500) -> RateBoard:
    """Bundle price with discount authority judged."""
    refuse_empty(assets, "rate_no_assets", "no rate-card assets declared")
    _rate_bad(not 0 <= discount_bp <= 10000, "rate_discount_out_of_range",
              "bundle discount out of range")
    gross = 0
    for asset in assets:
        refuse_negative("rate_price_negative", f"asset {asset.rate_asset!r}",
                        asset.rate_price_cents)
        gross += asset.rate_price_cents
    discount = percent_cents(gross, discount_bp)
    verdict = ("discount_over_authority" if discount_bp > authority_cap_bp
               else "within_authority")
    return RateBoard(len(assets), gross, discount, gross - discount,
                     verdict)
