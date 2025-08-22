"""Sponsor activation delivery against contracted assets.

Activation contracts promise assets (board minutes, posts,
appearances); delivery is judged per asset type with the
exact undelivered count, so over-delivery on posts cannot
mask missing board minutes.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ActivationAsset", "ActivationBoard", "ActivationLine",
           "activation_board")


class ActivationAsset(NamedTuple):
    """One contracted activation asset type."""

    activation_asset: str
    activation_contracted: int
    activation_delivered: int


class ActivationLine(NamedTuple):
    """Delivery verdict for one asset type."""

    activation_line_asset: str
    activation_line_delivery_bp: int
    activation_line_undelivered: int
    activation_line_verdict: str


class ActivationBoard(NamedTuple):
    """All assets with undelivered types counted."""

    activation_lines: tuple[ActivationLine, ...]
    activation_short_types: int


def activation_board(assets: Sequence[ActivationAsset]) -> ActivationBoard:
    """Delivered against contracted, per asset type."""
    refuse_empty(assets, "activation_no_assets",
                 "no activation assets declared")
    lines: list[ActivationLine] = []
    short_types = 0
    for asset in assets:
        refuse_negative("activation_count_negative",
                        f"asset {asset.activation_asset!r}",
                        asset.activation_contracted,
                        asset.activation_delivered)
        undelivered = max(0, asset.activation_contracted
                          - asset.activation_delivered)
        verdict = ("undelivered" if undelivered
                   else "over_delivered"
                   if asset.activation_delivered > asset.activation_contracted
                   else "delivered")
        short_types += verdict == "undelivered"
        lines.append(ActivationLine(
            asset.activation_asset,
            basis_points_of(asset.activation_delivered,
                            asset.activation_contracted),
            undelivered, verdict))
    lines.sort(key=lambda line: line.activation_line_delivery_bp)
    return ActivationBoard(tuple(lines), short_types)
