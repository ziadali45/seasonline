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

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("PlayerValuation", "SaleProceeds", "SellOnSplit",
           "age_factor_bp", "contract_factor_bp", "gross_up_fee",
           "injury_factor_bp", "performance_factor_bp", "projected_value",
           "sale_proceeds", "sell_on_split", "value_player", "value_range")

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

    Each year short of the peak discounts by ``rise_bp_per_year``,
    each year past it by the steeper ``decline_bp_per_year``;
    compounding keeps the factor positive without a silent floor.
    """
    if not 15 <= age_years <= 45:
        raise RefusalError("transfer_age", "age outside 15..45 years")
    if not 20 <= peak_age <= 35:
        raise RefusalError("transfer_peak_age", "peak age outside 20..35")
    if not 0 <= rise_bp_per_year <= 5_000:
        raise RefusalError("transfer_rise", "rise outside 0..5000 bp/year")
    if not 0 <= decline_bp_per_year <= 5_000:
        raise RefusalError("transfer_decline", "decline outside 0..5000 bp/year")
    if age_years < peak_age:
        return _compound(NEUTRAL_BP, peak_age - age_years, rise_bp_per_year)
    return _compound(NEUTRAL_BP, age_years - peak_age, decline_bp_per_year)


def contract_factor_bp(months_remaining: int, *,
                       full_months: int = 36) -> int:
    """Contract factor: full value at ``full_months`` or more left.

    Linear in months remaining below that, exactly zero with no
    contract left -- a free agent commands no fee in this model.
    """
    if not 0 <= months_remaining <= 72:
        raise RefusalError("transfer_contract_months", "contract months outside 0..72")
    if not 1 <= full_months <= 72:
        raise RefusalError("transfer_full_months", "full-contract months outside 1..72")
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
        raise RefusalError("transfer_performance_rails", "performance rails must bracket 10000 bp")
    if not floor_bp <= performance_bp <= ceiling_bp:
        raise RefusalError("transfer_performance", "performance outside the declared rails")
    return performance_bp


def injury_factor_bp(days_missed: int, *, window_days: int = 730,
                     max_discount_bp: int = 4_000) -> int:
    """Injury-history factor from days missed inside the window.

    The discount grows linearly with the share of the window
    missed, reaching ``max_discount_bp`` only for a player who
    missed the whole window.  A clean record is exactly neutral.
    """
    if not 1 <= window_days <= 3_650:
        raise RefusalError("transfer_injury_window", "injury window outside 1..3650 days")
    if not 0 <= days_missed <= window_days:
        raise RefusalError("transfer_injury_days", "days missed outside the declared window")
    if not 0 <= max_discount_bp <= 9_000:
        raise RefusalError("transfer_injury_discount", "max injury discount outside 0..9000 bp")
    discount = max_discount_bp * days_missed // window_days
    return NEUTRAL_BP - discount


class PlayerValuation(NamedTuple):
    """Base value, every factor applied, and the exact result."""

    base_value_cents: int
    age_bp: int
    contract_bp: int
    performance_bp: int
    injury_bp: int
    value_cents: int


def value_player(base_value_cents: int, *, age_years: int,
                 contract_months: int, performance_bp: int,
                 injury_days: int, peak_age: int = 27,
                 rise_bp_per_year: int = 800,
                 decline_bp_per_year: int = 1_200,
                 full_contract_months: int = 36) -> PlayerValuation:
    """Value a player by applying the four factors in fixed order.

    Age, then contract, then performance, then injury, rounding
    half-up after each step; the returned breakdown names every
    factor so the arithmetic can be replayed exactly.  A player
    out of contract values at exactly zero whatever the rest say.
    """
    if base_value_cents <= 0:
        raise RefusalError("transfer_base_value", "base value must be positive")
    age_bp = age_factor_bp(age_years, peak_age=peak_age,
                           rise_bp_per_year=rise_bp_per_year,
                           decline_bp_per_year=decline_bp_per_year)
    contract_bp = contract_factor_bp(contract_months,
                                     full_months=full_contract_months)
    perf_bp = performance_factor_bp(performance_bp)
    hurt_bp = injury_factor_bp(injury_days)
    value = base_value_cents
    for factor in (age_bp, contract_bp, perf_bp, hurt_bp):
        value = _scale(value, factor)
    return PlayerValuation(base_value_cents, age_bp, contract_bp,
                           perf_bp, hurt_bp, value)


def projected_value(base_value_cents: int, *, age_years: int,
                    contract_months: int, performance_bp: int,
                    injury_days: int, months_ahead: int,
                    peak_age: int = 27) -> PlayerValuation:
    """Value ``months_ahead`` later: older, with less contract left.

    Age advances by whole years, the contract runs down month for
    month; performance and injury history stay at today's
    declaration.  Projecting past contract expiry values at zero.
    """
    if not 0 <= months_ahead <= 72:
        raise RefusalError("transfer_projection_months", "projection outside 0..72 months")
    return value_player(
        base_value_cents,
        age_years=age_years + months_ahead // 12,
        contract_months=max(0, contract_months - months_ahead),
        performance_bp=performance_bp,
        injury_days=injury_days,
        peak_age=peak_age,
    )


def value_range(base_value_cents: int, *, age_years: int,
                contract_months: int, performance_bp: int,
                injury_days: int, spread_bp: int = 1_500,
                ) -> tuple[int, int, int]:
    """(low, central, high) values under a symmetric base spread.

    The spread scales the central value, so the range widens with
    the player's own value rather than by a flat cent amount.
    """
    if not 0 <= spread_bp <= 9_000:
        raise RefusalError("transfer_spread", "spread outside 0..9000 bp")
    central = value_player(base_value_cents, age_years=age_years,
                           contract_months=contract_months,
                           performance_bp=performance_bp,
                           injury_days=injury_days).value_cents
    low = _scale(central, NEUTRAL_BP - spread_bp)
    high = _scale(central, NEUTRAL_BP + spread_bp)
    return low, central, high


class SellOnSplit(NamedTuple):
    """A fee split by a sell-on clause: basis, owed, retained."""

    fee_cents: int
    basis_cents: int
    sell_on_cents: int
    retained_cents: int


class SaleProceeds(NamedTuple):
    """Net proceeds after sell-on, agent, and solidarity shares."""

    fee_cents: int
    sell_on_cents: int
    agent_cents: int
    solidarity_cents: int
    net_cents: int


def _check_fee(fee_cents: int, sell_on_bp: int) -> None:
    if fee_cents < 0:
        raise RefusalError("transfer_fee", "fee is negative")
    if not 0 <= sell_on_bp <= NEUTRAL_BP:
        raise RefusalError("transfer_sell_on_bp", "sell-on outside 0..10000 bp")


def sell_on_split(fee_cents: int, sell_on_bp: int, *,
                  profit_only: bool = False,
                  original_fee_cents: int = 0) -> SellOnSplit:
    """Split ``fee_cents`` under a sell-on clause, exactly.

    By default the clause takes ``sell_on_bp`` of the whole fee;
    with ``profit_only``, that share of profit over the original
    fee only, and a sale at or below it owes exactly nothing.
    """
    _check_fee(fee_cents, sell_on_bp)
    if original_fee_cents < 0:
        raise RefusalError("transfer_original_fee", "original fee is negative")
    basis = max(0, fee_cents - original_fee_cents) if profit_only else fee_cents
    owed = _scale(basis, sell_on_bp)
    return SellOnSplit(fee_cents, basis, owed, fee_cents - owed)


def sale_proceeds(fee_cents: int, *, sell_on_bp: int = 0,
                  agent_bp: int = 0, solidarity_bp: int = 0,
                  profit_only: bool = False,
                  original_fee_cents: int = 0) -> SaleProceeds:
    """Net a fee after sell-on, agent, and solidarity deductions.

    Agent and solidarity shares are taken on the whole fee, the
    sell-on on its declared basis; deductions that would exceed
    the fee are refused rather than netting below zero.
    """
    split = sell_on_split(fee_cents, sell_on_bp, profit_only=profit_only,
                          original_fee_cents=original_fee_cents)
    for label, bp in (("agent", agent_bp), ("solidarity", solidarity_bp)):
        if not 0 <= bp <= NEUTRAL_BP:
            raise RefusalError(f"transfer_{label}_bp", f"{label} share outside 0..10000 bp")
    agent = _scale(fee_cents, agent_bp)
    solidarity = _scale(fee_cents, solidarity_bp)
    net = fee_cents - split.sell_on_cents - agent - solidarity
    if net < 0:
        raise RefusalError("transfer_deductions", "deductions exceed the fee")
    return SaleProceeds(fee_cents, split.sell_on_cents, agent,
                        solidarity, net)


def gross_up_fee(target_net_cents: int, *, sell_on_bp: int = 0,
                 agent_bp: int = 0, solidarity_bp: int = 0) -> int:
    """Smallest fee netting at least ``target_net_cents``.

    All shares are taken on the whole fee, so the fee is the exact
    ceiling of the target over the retained share.
    """
    if target_net_cents <= 0:
        raise RefusalError("transfer_target_net", "target net must be positive")
    for bp in (sell_on_bp, agent_bp, solidarity_bp):
        if not 0 <= bp <= NEUTRAL_BP:
            raise RefusalError("transfer_share_bp", "a share is outside 0..10000 bp")
    retained_bp = NEUTRAL_BP - sell_on_bp - agent_bp - solidarity_bp
    if retained_bp <= 0:
        raise RefusalError("transfer_deductions", "shares leave nothing to net")
    fee = -(-target_net_cents * NEUTRAL_BP // retained_bp)
    while sale_proceeds(fee, sell_on_bp=sell_on_bp, agent_bp=agent_bp,
                        solidarity_bp=solidarity_bp).net_cents < target_net_cents:
        fee += 1
    return fee
