"""Player transfer valuation from declared model factors.

A base value in exact integer cents -- what a peak-age player with
a full contract, average performance, and a clean injury record
would fetch -- is scaled by four declared factors in basis points:
an age curve around a peak age, contract months remaining, recent
performance, and injury history.  Each factor applies with half-up
rounding in a fixed order so the breakdown reconciles to the cent.
Sell-on clauses and sale proceeds split a fee exactly; no factor
is clamped or corrected silently, bad declarations are refusals.
"""

from __future__ import annotations

from seasonline.errors import RefusalError

__all__ = ("age_factor_bp", "contract_factor_bp", "injury_factor_bp",
           "performance_factor_bp")

NEUTRAL_BP = 10_000


def _scale(amount: int, bp: int) -> int:
    """``amount`` scaled by ``bp`` basis points, rounded half-up."""
    return (amount * bp + NEUTRAL_BP // 2) // NEUTRAL_BP


def _compound(factor_bp: int, years: int, step_bp: int) -> int:
    """Discount ``factor_bp`` by ``step_bp`` per year, compounding."""
    for _ in range(years):
        factor_bp = _scale(factor_bp, NEUTRAL_BP - step_bp)
    return factor_bp


def age_factor_bp(age_years: int, *, peak_age: int = 27,
                  rise_bp_per_year: int = 800,
                  decline_bp_per_year: int = 1_200) -> int:
    """Age-curve factor: 10_000 at peak, compounding away from it.

    Each year short of the peak discounts by ``rise_bp_per_year``
    (unproven potential), each year past it by the steeper
    ``decline_bp_per_year``.  Compounding keeps the factor
    positive at any declared age without a silent floor.
    """
    if not 15 <= age_years <= 45:
        raise RefusalError("transfer_age", "age outside 15..45 years")
    if not 20 <= peak_age <= 35:
        raise RefusalError("transfer_peak_age", "peak age outside 20..35")
    if not 0 <= rise_bp_per_year <= 5_000:
        raise RefusalError("transfer_rise", "rise outside 0..5000 bp/year")
    if not 0 <= decline_bp_per_year <= 5_000:
        raise RefusalError("transfer_decline",
                           "decline outside 0..5000 bp/year")
    if age_years < peak_age:
        return _compound(NEUTRAL_BP, peak_age - age_years, rise_bp_per_year)
    return _compound(NEUTRAL_BP, age_years - peak_age, decline_bp_per_year)


def contract_factor_bp(months_remaining: int, *,
                       full_months: int = 36) -> int:
    """Contract factor: full value at ``full_months`` or more left.

    Linear in months remaining below that, and exactly zero with
    no contract left -- a free agent commands no transfer fee in
    this model, however good the other factors look.
    """
    if not 0 <= months_remaining <= 72:
        raise RefusalError("transfer_contract_months",
                           "contract months outside 0..72")
    if not 1 <= full_months <= 72:
        raise RefusalError("transfer_full_months",
                           "full-contract months outside 1..72")
    return NEUTRAL_BP * min(months_remaining, full_months) // full_months


def performance_factor_bp(performance_bp: int, *,
                          floor_bp: int = 5_000,
                          ceiling_bp: int = 15_000) -> int:
    """Performance factor, validated against declared rails.

    ``performance_bp`` is the caller's rating index where 10_000
    is league average; the rails refuse ratings the model was not
    declared to price rather than extrapolating them.
    """
    if not 0 < floor_bp <= NEUTRAL_BP <= ceiling_bp:
        raise RefusalError("transfer_performance_rails",
                           "performance rails must bracket 10000 bp")
    if not floor_bp <= performance_bp <= ceiling_bp:
        raise RefusalError("transfer_performance",
                           "performance outside the declared rails")
    return performance_bp


def injury_factor_bp(days_missed: int, *, window_days: int = 730,
                     max_discount_bp: int = 4_000) -> int:
    """Injury-history factor from days missed inside the window.

    The discount grows linearly with the share of the window
    missed, reaching ``max_discount_bp`` only for a player who
    missed the whole window.  A clean record is exactly neutral.
    """
    if not 1 <= window_days <= 3_650:
        raise RefusalError("transfer_injury_window",
                           "injury window outside 1..3650 days")
    if not 0 <= days_missed <= window_days:
        raise RefusalError("transfer_injury_days",
                           "days missed outside the declared window")
    if not 0 <= max_discount_bp <= 9_000:
        raise RefusalError("transfer_injury_discount",
                           "max injury discount outside 0..9000 bp")
    discount = max_discount_bp * days_missed // window_days
    return NEUTRAL_BP - discount
