"""Sponsor exposure valuation from boards, broadcast, and audience.

Exposure is declared, not estimated from hidden constants: boards
on display, broadcast minutes they are carried for, the average
audience watching each minute, and the share of that time a board
is actually visible.  Impressions price off a rate card in exact
cents per thousand, and category exclusivity adds a declared
premium in basis points.  Make-good shortfalls credit the value
of impressions guaranteed but not delivered.  Every amount is
exact integer cents; bad declarations are typed refusals.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("MakeGood", "PackageValuation", "SponsorAsset",
           "SponsorValuation", "delivery_bp", "exposure_impressions",
           "make_good", "media_value_cents", "package_value",
           "sponsor_value")

NEUTRAL_BP = 10_000


class SponsorValuation(NamedTuple):
    """Impressions, base media value, premium, and exact total."""

    impressions: int
    base_value_cents: int
    exclusivity_premium_cents: int
    total_value_cents: int


def _scale(amount: int, bp: int) -> int:
    """``amount`` scaled by ``bp`` basis points, rounded half-up."""
    return (amount * bp + NEUTRAL_BP // 2) // NEUTRAL_BP


def _check_exposure(boards: int, broadcast_minutes: int, audience: int,
                    visibility_bp: int) -> None:
    if boards <= 0:
        raise RefusalError("sponsor_boards", "boards must be positive")
    if broadcast_minutes <= 0:
        raise RefusalError("sponsor_minutes",
                           "broadcast minutes must be positive")
    if audience <= 0:
        raise RefusalError("sponsor_audience", "audience must be positive")
    if not 0 < visibility_bp <= NEUTRAL_BP:
        raise RefusalError("sponsor_visibility",
                           "visibility outside 1..10000 bp")


def exposure_impressions(boards: int, broadcast_minutes: int, *,
                         audience: int,
                         visibility_bp: int = NEUTRAL_BP) -> int:
    """Viewer-impressions: boards x minutes x audience x visibility.

    Each visible board in a broadcast minute is one impression per
    viewer, so the declared visibility share scales the raw board
    minutes before the audience multiplies them.  Rounded half-up.
    """
    _check_exposure(boards, broadcast_minutes, audience, visibility_bp)
    raw = boards * broadcast_minutes * audience
    return (raw * visibility_bp + NEUTRAL_BP // 2) // NEUTRAL_BP


def media_value_cents(impressions: int, *,
                      rate_cents_per_thousand: int) -> int:
    """Rate-card value of ``impressions``, rounded half-up to cents.

    Zero impressions are worth exactly zero; a non-positive rate
    is refused because a free rate card prices nothing honestly.
    """
    if impressions < 0:
        raise RefusalError("sponsor_impressions", "impressions are negative")
    if rate_cents_per_thousand <= 0:
        raise RefusalError("sponsor_rate", "rate must be positive")
    return (impressions * rate_cents_per_thousand + 500) // 1_000


def sponsor_value(boards: int, broadcast_minutes: int, *, audience: int,
                  rate_cents_per_thousand: int,
                  visibility_bp: int = NEUTRAL_BP,
                  exclusivity_bp: int = 0) -> SponsorValuation:
    """Value one sponsor placement including exclusivity premium.

    The premium is ``exclusivity_bp`` on top of the base media
    value -- the price of keeping rival brands in the category
    off every board -- reported separately so base and premium
    reconcile exactly to the total.
    """
    if not 0 <= exclusivity_bp <= 20_000:
        raise RefusalError("sponsor_exclusivity",
                           "exclusivity premium outside 0..20000 bp")
    impressions = exposure_impressions(boards, broadcast_minutes,
                                       audience=audience,
                                       visibility_bp=visibility_bp)
    base = media_value_cents(impressions,
                             rate_cents_per_thousand=rate_cents_per_thousand)
    total = _scale(base, NEUTRAL_BP + exclusivity_bp)
    return SponsorValuation(impressions, base, total - base, total)


class MakeGood(NamedTuple):
    """Guaranteed vs delivered impressions and the credit owed."""

    guaranteed_impressions: int
    delivered_impressions: int
    shortfall_impressions: int
    delivery_bp: int
    credit_cents: int


class SponsorAsset(NamedTuple):
    """One named placement inside a sponsor package."""

    name: str
    boards: int
    broadcast_minutes: int
    audience: int
    rate_cents_per_thousand: int
    visibility_bp: int = NEUTRAL_BP


class PackageValuation(NamedTuple):
    """Per-asset values plus package totals with premium applied."""

    assets: tuple[tuple[str, SponsorValuation], ...]
    impressions: int
    base_value_cents: int
    exclusivity_premium_cents: int
    total_value_cents: int


def delivery_bp(delivered_impressions: int,
                guaranteed_impressions: int) -> int:
    """Delivered share of the guarantee in bp; over-delivery >10000."""
    if guaranteed_impressions <= 0:
        raise RefusalError("sponsor_guarantee",
                           "guaranteed impressions must be positive")
    if delivered_impressions < 0:
        raise RefusalError("sponsor_delivered",
                           "delivered impressions are negative")
    return delivered_impressions * NEUTRAL_BP // guaranteed_impressions


def make_good(guaranteed_impressions: int, delivered_impressions: int, *,
              rate_cents_per_thousand: int,
              exclusivity_bp: int = 0) -> MakeGood:
    """Credit owed for impressions guaranteed but not delivered.

    The shortfall prices at the same rate card, with the same
    exclusivity premium the sponsor paid, so the credit returns
    exactly what the undelivered exposure was sold for.  Meeting
    or beating the guarantee owes exactly zero.
    """
    if not 0 <= exclusivity_bp <= 20_000:
        raise RefusalError("sponsor_exclusivity",
                           "exclusivity premium outside 0..20000 bp")
    share = delivery_bp(delivered_impressions, guaranteed_impressions)
    shortfall = max(0, guaranteed_impressions - delivered_impressions)
    base = media_value_cents(shortfall,
                             rate_cents_per_thousand=rate_cents_per_thousand)
    credit = _scale(base, NEUTRAL_BP + exclusivity_bp)
    return MakeGood(guaranteed_impressions, delivered_impressions,
                    shortfall, share, credit)


def package_value(assets: tuple[SponsorAsset, ...], *,
                  exclusivity_bp: int = 0) -> PackageValuation:
    """Value a multi-asset package, premium once on the package base.

    Assets keep their own boards, minutes, audience, and rate;
    exclusivity is a property of the category deal, so its premium
    applies to the summed base rather than asset by asset, and
    duplicate asset names are refused so lines stay identifiable.
    """
    if not assets:
        raise RefusalError("sponsor_no_assets", "no assets declared")
    names = [asset.name for asset in assets]
    if any(not name.strip() for name in names):
        raise RefusalError("sponsor_asset_name", "asset name is blank")
    if len(set(names)) != len(names):
        raise RefusalError("sponsor_duplicate_asset",
                           "asset names must be unique")
    if not 0 <= exclusivity_bp <= 20_000:
        raise RefusalError("sponsor_exclusivity",
                           "exclusivity premium outside 0..20000 bp")
    valued = tuple(
        (asset.name, sponsor_value(
            asset.boards, asset.broadcast_minutes, audience=asset.audience,
            rate_cents_per_thousand=asset.rate_cents_per_thousand,
            visibility_bp=asset.visibility_bp))
        for asset in assets)
    base = sum(value.base_value_cents for _, value in valued)
    total = _scale(base, NEUTRAL_BP + exclusivity_bp)
    return PackageValuation(
        assets=valued,
        impressions=sum(value.impressions for _, value in valued),
        base_value_cents=base,
        exclusivity_premium_cents=total - base,
        total_value_cents=total,
    )
