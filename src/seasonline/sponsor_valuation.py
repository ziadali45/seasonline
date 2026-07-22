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

__all__ = ("SponsorValuation", "exposure_impressions",
           "media_value_cents", "sponsor_value")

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
