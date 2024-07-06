"""Sponsorship renewal pricing and invoiced reconciliation.

Split from ``sponsorship`` at the renewal seam: package pricing,
exclusivity and instalments stay there, while the price of
keeping a sponsor and the reconciliation of what they were
actually invoiced live here.  ``sponsorship`` re-exports the
public names so existing callers keep one import home.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _sponsor_bad
from seasonline.money import basis_points_of


class RenewalQuote(NamedTuple):
    """Renewal price with uplift and loyalty terms applied."""

    renewal_base_cents: int
    renewal_uplift_bp: int
    renewal_loyalty_bp: int
    renewal_cents: int
    renewal_change_bp: int


def renewal_quote(current_cents: int, *, seasons_held: int,
                  uplift_bp: int = 500,
                  loyalty_bp_per_season: int = 100,
                  loyalty_cap_bp: int = 1000) -> RenewalQuote:
    """Price a renewal: headline uplift less earned loyalty discount.

    Loyalty accrues per completed season held, capped, and offsets
    the uplift before either touches money -- the net rate applies
    once, floored, so a long-held sponsor can renew below the
    headline rise and the change rate says by how much.
    """
    _sponsor_bad(current_cents <= 0, "sponsor_renewal_base",
                 "current renewal base must be positive cents")
    _sponsor_bad(not 0 <= seasons_held <= 50, "sponsor_renewal_seasons",
                 "seasons held must lie in 0..50")
    _sponsor_bad(not 0 <= uplift_bp <= 5000, "sponsor_renewal_uplift",
                 "renewal uplift must lie in 0..5000bp")
    _sponsor_bad(not 0 <= loyalty_bp_per_season <= 1000,
                 "sponsor_renewal_loyalty",
                 "loyalty rate must lie in 0..1000bp per season")
    _sponsor_bad(not 0 <= loyalty_cap_bp <= 5000, "sponsor_renewal_loyalty_cap",
                 "loyalty cap must lie in 0..5000bp")
    loyalty_bp = min(loyalty_cap_bp, seasons_held * loyalty_bp_per_season)
    net_bp = uplift_bp - loyalty_bp
    renewal_cents = current_cents * (10_000 + net_bp) // 10_000
    return RenewalQuote(
        renewal_base_cents=current_cents, renewal_uplift_bp=uplift_bp,
        renewal_loyalty_bp=loyalty_bp, renewal_cents=renewal_cents,
        renewal_change_bp=net_bp)


class InvoicedReconciliation(NamedTuple):
    """Package price against invoiced and paid totals for a sponsor."""

    reconciliation_package_cents: int
    reconciliation_invoiced_cents: int
    reconciliation_paid_cents: int
    reconciliation_uninvoiced_cents: int
    reconciliation_outstanding_cents: int
    reconciliation_invoiced_bp: int
    reconciliation_status: str


def invoiced_reconciliation(package_cents: int, invoiced_cents: int,
                            paid_cents: int) -> InvoicedReconciliation:
    """Reconcile a package price with what was invoiced and paid.

    Over-invoicing and over-payment are statuses, not clamps: the
    signed gaps stay visible so an operator can credit or refund
    exactly.  ``settled`` needs the full package invoiced and paid;
    anything invoiced beyond the package is ``over_invoiced`` even
    when paid, because the sponsor was billed for rights not sold.
    """
    _sponsor_bad(package_cents <= 0, "sponsor_reconciliation_package",
                 "reconciled package price must be positive cents")
    _sponsor_bad(invoiced_cents < 0, "sponsor_reconciliation_invoiced",
                 "invoiced total must not be negative")
    _sponsor_bad(paid_cents < 0, "sponsor_reconciliation_paid",
                 "paid total must not be negative")
    uninvoiced = package_cents - invoiced_cents
    outstanding = invoiced_cents - paid_cents
    status = ("over_invoiced" if uninvoiced < 0
              else "over_paid" if outstanding < 0
              else "settled" if uninvoiced == 0 and outstanding == 0
              else "part_invoiced" if uninvoiced > 0
              else "awaiting_payment")
    return InvoicedReconciliation(
        reconciliation_package_cents=package_cents,
        reconciliation_invoiced_cents=invoiced_cents,
        reconciliation_paid_cents=paid_cents,
        reconciliation_uninvoiced_cents=uninvoiced,
        reconciliation_outstanding_cents=outstanding,
        reconciliation_invoiced_bp=basis_points_of(invoiced_cents,
                                                   package_cents),
        reconciliation_status=status)
