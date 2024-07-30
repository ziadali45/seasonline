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
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _sponsor_bad
from seasonline.money import basis_points_of, split_cents
from seasonline.sponsorship_renewal import (
    InvoicedReconciliation,
    RenewalQuote,
    invoiced_reconciliation,
    renewal_quote,
)
from seasonline.timeutil import add_months, parse_date

__all__ = ["InvoicedReconciliation", "RenewalQuote",
           "invoiced_reconciliation", "renewal_quote"]

RIGHTS = ("naming", "shirt", "board", "programme", "digital", "hospitality")

# Season rate card in cents per right, before tier multiplier.
_RATE_CARD_CENTS = {"naming": 2_500_000, "shirt": 1_500_000,
                    "board": 600_000, "programme": 250_000,
                    "digital": 400_000, "hospitality": 350_000}
_TIER_MULTIPLIER_BP = {"title": 15_000, "official": 10_000,
                       "partner": 7_500, "supplier": 5_000}


def _checked_rights(rights: Sequence[str]) -> None:
    """Every named right is one the league sells."""
    _sponsor_bad(any(right not in RIGHTS for right in rights),
                 "sponsor_right_unknown", f"rights must be among {RIGHTS}")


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
    _checked_rights(rights)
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


class SponsorDeal(NamedTuple):
    """One sponsor's category, rights and coverage window."""

    deal_sponsor: str
    deal_category: str
    deal_rights: tuple[str, ...]
    deal_starts_on: str
    deal_ends_on: str
    deal_exclusive: bool = True


def exclusivity_conflicts(deals: Sequence[SponsorDeal]) -> tuple[str, ...]:
    """Category/right clashes between overlapping exclusive deals.

    Two deals conflict when their windows overlap, they share a
    category or a right, and at least one is exclusive in that
    category.  Non-exclusive deals in different categories sharing
    no right coexist; naming rights conflict with any other naming
    deal whatever the category, because a league has one name.
    """
    checked_deals: list[tuple[SponsorDeal, date, date]] = []
    for deal in deals:
        _sponsor_bad(not deal.deal_sponsor.strip(), "sponsor_deal_name",
                     "sponsor deal name must be non-blank")
        _sponsor_bad(not deal.deal_category.strip(), "sponsor_deal_category",
                     "sponsor category must be non-blank")
        _checked_rights(deal.deal_rights)
        deal_start = parse_date(deal.deal_starts_on, field="deal_starts_on")
        deal_end = parse_date(deal.deal_ends_on, field="deal_ends_on")
        _sponsor_bad(deal_start > deal_end, "sponsor_deal_span",
                     "sponsor deal starts after it ends")
        checked_deals.append((deal, deal_start, deal_end))
    sponsor_names = [deal.deal_sponsor for deal, _start, _end in checked_deals]
    _sponsor_bad(len(set(sponsor_names)) != len(sponsor_names),
                 "sponsor_deal_duplicate", "one deal per sponsor in a judgement")
    conflicts: list[str] = []
    for left_index, (left, left_start, left_end) in enumerate(checked_deals):
        for right, right_start, right_end in checked_deals[left_index + 1:]:
            overlapping = left_start <= right_end and right_start <= left_end
            shared_rights = sorted(set(left.deal_rights) & set(right.deal_rights))
            pair = f"{left.deal_sponsor}/{right.deal_sponsor}"
            exclusive_pair = left.deal_exclusive or right.deal_exclusive
            conflict = (
                f"naming_conflict:{pair}" if "naming" in shared_rights
                else f"category_exclusive:{left.deal_category}:{pair}"
                if left.deal_category == right.deal_category and exclusive_pair
                else f"right_exclusive:{','.join(shared_rights)}:{pair}"
                if shared_rights and exclusive_pair else "")
            if overlapping and conflict:
                conflicts.append(conflict)
    return tuple(conflicts)


class SponsorInstalment(NamedTuple):
    """One dated instalment of a sponsorship package price."""

    sponsor_instalment_number: int
    instalment_due_on: str
    instalment_cents: int


def sponsor_instalments(total_cents: int, count: int, *,
                       first_due_on: str,
                       interval_months: int = 3) -> tuple[SponsorInstalment, ...]:
    """Split a package price into dated instalments, exact to the cent.

    Remainder cents land on the earliest instalments (the shared
    ``split_cents`` rule), and due dates anchor on the first due day
    so a month-end schedule does not drift.
    """
    _sponsor_bad(total_cents <= 0, "sponsor_instalment_total",
                 "package price must be positive cents")
    _sponsor_bad(not 1 <= count <= 24, "sponsor_instalment_count",
                 "instalment count must lie in 1..24")
    _sponsor_bad(not 1 <= interval_months <= 12, "sponsor_instalment_interval",
                 "instalment interval must lie in 1..12 months")
    first_due = parse_date(first_due_on, field="first_due_on")
    sponsor_amounts = split_cents(total_cents, count)
    return tuple(SponsorInstalment(
        sponsor_instalment_number=index + 1,
        instalment_due_on=add_months(
            first_due, index * interval_months).isoformat(),
        instalment_cents=sponsor_amounts[index]) for index in range(count))


def sponsor_late_charge(amount_cents: int, *, due_on: str, as_of: str,
                        grace_days: int = 14,
                        late_bp_per_month: int = 150) -> int:
    """Late charge on an overdue sponsor instalment, in cents.

    Nothing accrues inside the grace window; after it, each started
    30-day month past grace charges ``late_bp_per_month`` of the
    instalment, floored once.  Paid-on-time is exactly zero, never a
    negative rebate for early payment.
    """
    _sponsor_bad(amount_cents <= 0, "sponsor_late_amount",
                 "late charge needs a positive instalment")
    _sponsor_bad(not 0 <= grace_days <= 90, "sponsor_late_grace",
                 "grace window must lie in 0..90 days")
    _sponsor_bad(not 0 <= late_bp_per_month <= 2000, "sponsor_late_rate",
                 "late rate must lie in 0..2000bp per month")
    due_day = parse_date(due_on, field="due_on")
    late_reading_day = parse_date(as_of, field="as_of")
    overdue_days = (late_reading_day - due_day).days - grace_days
    started_months = (overdue_days + 29) // 30 if overdue_days > 0 else 0
    return amount_cents * late_bp_per_month * started_months // 10_000
