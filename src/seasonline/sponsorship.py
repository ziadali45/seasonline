"""Sponsorship packages: rate card, exclusivity and invoicing.

Pure functions over caller-supplied package facts and dates; money
is USD integer cents throughout.  A package is a bundle of rights
(naming, shirt, board, programme) priced from a rate card, pro-rated
by the share of the season it actually covers.  Category exclusivity
is judged exactly -- two active sponsors in one exclusive category
conflict, however small the second deal -- and instalment invoicing
sums to the package price to the cent.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _sponsor_bad
from seasonline.money import basis_points_of
from seasonline.timeutil import parse_date

RIGHTS = ("naming", "shirt", "board", "programme", "digital", "hospitality")

# Season rate card in cents per right, before tier multiplier.
_RATE_CARD_CENTS = {"naming": 2_500_000, "shirt": 1_500_000,
                    "board": 600_000, "programme": 250_000,
                    "digital": 400_000, "hospitality": 350_000}
_TIER_MULTIPLIER_BP = {"title": 15_000, "official": 10_000,
                       "partner": 7_500, "supplier": 5_000}


class PackageQuote(NamedTuple):
    """Priced sponsorship package for a covered season share."""

    quote_tier: str
    quote_rights: tuple[str, ...]
    quote_season_cents: int
    quote_covered_days: int
    quote_season_days: int
    quote_prorated_cents: int
    quote_share_bp: int


def package_quote(tier: str, rights: Sequence[str], *,
                  season_starts_on: str, season_ends_on: str,
                  starts_on: str, ends_on: str) -> PackageQuote:
    """Price a package pro-rated by covered days of the season.

    The season price is the rate-card sum of the rights at the tier
    multiplier (floored once).  Coverage outside the season refuses
    rather than pricing days the league cannot sell; the pro-rated
    price floors, and the share is reported beside it so the floor
    is never mistaken for the exact fraction.
    """
    _sponsor_bad(tier not in _TIER_MULTIPLIER_BP, "sponsor_tier",
                 f"package tier must be one of {tuple(_TIER_MULTIPLIER_BP)}")
    _sponsor_bad(not rights, "sponsor_rights_empty",
                 "a package needs at least one right")
    _sponsor_bad(any(right not in RIGHTS for right in rights),
                 "sponsor_right_unknown", f"rights must be among {RIGHTS}")
    _sponsor_bad(len(set(rights)) != len(rights), "sponsor_right_duplicate",
                 "each right is sold once per package")
    quote_season_start = parse_date(season_starts_on, field="season_starts_on")
    quote_season_end = parse_date(season_ends_on, field="season_ends_on")
    cover_start = parse_date(starts_on, field="starts_on")
    cover_end = parse_date(ends_on, field="ends_on")
    _sponsor_bad(quote_season_start > quote_season_end, "sponsor_season_span",
                 "season starts after it ends")
    _sponsor_bad(cover_start > cover_end, "sponsor_cover_span",
                 "package coverage starts after it ends")
    _sponsor_bad(cover_start < quote_season_start or cover_end > quote_season_end,
                 "sponsor_cover_outside_season",
                 "package coverage must lie inside the season")
    quote_season_days = (quote_season_end - quote_season_start).days + 1
    covered_days = (cover_end - cover_start).days + 1
    season_cents = (sum(_RATE_CARD_CENTS[right] for right in rights)
                    * _TIER_MULTIPLIER_BP[tier] // 10_000)
    return PackageQuote(
        quote_tier=tier, quote_rights=tuple(rights),
        quote_season_cents=season_cents, quote_covered_days=covered_days,
        quote_season_days=quote_season_days,
        quote_prorated_cents=season_cents * covered_days // quote_season_days,
        quote_share_bp=basis_points_of(covered_days, quote_season_days))
