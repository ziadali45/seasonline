"""Transfer clauses: sell-on, buy-back and training compensation.

Split from ``transfers_planning``: fee packages, loan terms, the
deadline queue and registration impact stay there, while the
clauses that price a player's next move -- sell-on share of a
resale, a depreciating buy-back price, and training compensation
by age band -- live here.  Money is integer cents, percentages
basis points floored once; ``transfers_planning`` re-exports
these names lazily for its existing callers.
"""

from typing import NamedTuple

from seasonline.errors import refuse_input_if as _tr_bad


class SellOn(NamedTuple):
    basis_cents: int
    due_cents: int
    net_resale_cents: int

class TrainingCompensation(NamedTuple):
    eligible: bool
    youth_cents: int
    senior_cents: int
    total_cents: int  # training compensation total cents


def sell_on_amount(original_fee_cents: int, resale_fee_cents: int, sell_on_bp: int, *,
                   basis: str = "profit") -> SellOn:
    """Sell-on due on profit (resale minus original, floored at zero) or fee.

    The basis choice matters most on a loss: profit basis owes nothing,
    fee basis still owes its percentage of whatever the resale fetched.
    """
    _tr_bad(original_fee_cents < 0, "sell_on_original", "original fee must not be negative")
    _tr_bad(resale_fee_cents < 0, "sell_on_resale", "resale fee must not be negative")
    _tr_bad(not 0 <= sell_on_bp <= 10_000, "sell_on_bp", "sell-on must lie in 0..10000bp")
    _tr_bad(basis not in ("profit", "fee"), "sell_on_basis", "basis must be profit or fee")
    basis_cents = max(resale_fee_cents - original_fee_cents, 0) if basis == "profit" \
        else resale_fee_cents
    due = basis_cents * sell_on_bp // 10_000
    return SellOn(basis_cents, due, resale_fee_cents - due)

def buy_back_price(original_fee_cents: int, seasons_elapsed: int,
                   depreciation_bp_per_season: int, *, floor_cents: int = 0,
                   premium_bp: int = 0) -> int:
    """Clause price: straight-line depreciation, then premium, then floor.
    """
    _tr_bad(original_fee_cents <= 0, "buy_back_fee", "original fee must be positive cents")
    _tr_bad(not 0 <= seasons_elapsed <= 20, "buy_back_seasons", "seasons must lie in 0..20")
    _tr_bad(not 0 <= depreciation_bp_per_season <= 10_000, "buy_back_depreciation",
            "depreciation must lie in 0..10000bp per season")
    _tr_bad(floor_cents < 0, "buy_back_floor", "buy-back floor must not be negative")
    _tr_bad(floor_cents > original_fee_cents, "buy_back_floor_above_fee", "floor above fee")
    _tr_bad(not 0 <= premium_bp <= 10_000, "buy_back_premium", "premium in 0..10000bp")
    remaining_bp = max(10_000 - depreciation_bp_per_season * seasons_elapsed, 0)
    depreciated = original_fee_cents * remaining_bp // 10_000
    return max(floor_cents, depreciated * (10_000 + premium_bp) // 10_000)

def training_compensation(age_years: int, youth_years: int, senior_years: int, *,
                          youth_rate_cents: int, senior_rate_cents: int,
                          cap_cents: int | None = None) -> TrainingCompensation:
    """Training fee by band: youth seasons (ages 12-15), senior (16-23).

    Players older than 23 attract no compensation.  A cap trims the senior
    component first, then youth, keeping components summing to the total.
    Claimed training years cannot exceed the span since age twelve.
    """
    _tr_bad(not 12 <= age_years <= 40, "training_age", "age must lie in 12..40 years")
    _tr_bad(youth_years < 0, "training_youth_years", "youth years must not be negative")
    _tr_bad(senior_years < 0, "training_senior_years", "senior years must not be negative")
    _tr_bad(youth_years > 4, "training_youth_band", "youth band spans at most 4 seasons")
    _tr_bad(senior_years > 8, "training_senior_band", "senior band spans at most 8 seasons")
    _tr_bad(youth_years + senior_years > age_years - 11, "training_years_span",
            "training years exceed the span since age twelve")
    _tr_bad(youth_rate_cents < 0, "training_youth_rate", "youth rate must not be negative")
    _tr_bad(senior_rate_cents < 0, "training_senior_rate", "senior rate must not be negative")
    _tr_bad(cap_cents is not None and cap_cents < 0, "training_cap", "cap must not be negative")
    if age_years > 23:
        return TrainingCompensation(False, 0, 0, 0)
    youth_cents = youth_years * youth_rate_cents
    senior_cents = senior_years * senior_rate_cents
    total = youth_cents + senior_cents
    if cap_cents is not None and total > cap_cents:
        excess = total - cap_cents
        senior_cut = min(senior_cents, excess)
        senior_cents -= senior_cut
        youth_cents -= excess - senior_cut
        total = cap_cents
    return TrainingCompensation(True, youth_cents, senior_cents, total)
