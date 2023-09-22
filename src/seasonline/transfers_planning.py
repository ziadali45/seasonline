"""Transfer planning engines: fees, loans, compensation and registration.

Pure functions over caller-supplied values.  Money is integer cents split
exactly (parts always sum to the whole), percentages are basis points
floored once, dates are explicit, and bad inputs are typed refusals.
"""

import calendar
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import InputError


class TransferPackage(NamedTuple):
    instalments: tuple[tuple[date, int], ...]
    guaranteed_cents: int
    bonus_cap_cents: int
    maximum_cents: int

class SellOn(NamedTuple):
    basis_cents: int
    due_cents: int
    net_resale_cents: int

class LoanTerms(NamedTuple):
    duration_days: int
    excluded_parent_fixtures: tuple[date, ...]
    parent_wage_cents: int
    borrowing_wage_cents: int
    recall_windows: tuple[tuple[date, date], ...]

class TrainingCompensation(NamedTuple):
    eligible: bool
    youth_cents: int
    senior_cents: int
    total_cents: int

class QueueEntry(NamedTuple):
    deal_id: str
    position: int
    status: str
    missing_gates: tuple[str, ...]

class RegistrationImpact(NamedTuple):
    size_before: int
    size_after: int
    homegrown_before: int
    homegrown_after: int
    slots_free_after: int
    homegrown_shortfall_after: int
    compliant_before: bool
    compliant_after: bool

def _tr_bad(flag: bool, code: str, message: str) -> None:
    if flag:
        raise InputError(code, message)

def _months_later(anchor: date, months: int) -> date:
    """Anchor-day month addition, shortening only inside a shorter month.
    """
    index = anchor.year * 12 + anchor.month - 1 + months
    year, month_zero = divmod(index, 12)
    return date(year, month_zero + 1,
                min(anchor.day, calendar.monthrange(year, month_zero + 1)[1]))

def transfer_package(fee_cents: int, instalment_count: int, first_due: date, *,
                     interval_months: int = 6,
                     appearance_bonus_cap_cents: int = 0) -> TransferPackage:
    """Guaranteed fee as dated instalments plus a capped appearance bonus.

    Remainder cents load onto the earliest instalments, so the schedule
    sums exactly to the fee; ``maximum_cents`` adds the full bonus cap.
    """
    _tr_bad(fee_cents <= 0, "transfer_fee", "transfer fee must be positive cents")
    _tr_bad(not 1 <= instalment_count <= 20, "transfer_instalments", "count must lie in 1..20")
    _tr_bad(not 1 <= interval_months <= 24, "transfer_interval", "interval must lie in 1..24m")
    _tr_bad(appearance_bonus_cap_cents < 0, "transfer_bonus_cap", "bonus cap below zero")
    base, remainder = divmod(fee_cents, instalment_count)
    schedule = tuple((_months_later(first_due, interval_months * step),
                      base + (1 if step < remainder else 0))
                     for step in range(instalment_count))
    return TransferPackage(schedule, fee_cents, appearance_bonus_cap_cents,
                           fee_cents + appearance_bonus_cap_cents)

def appearance_bonus_due(per_block_cents: int, block_appearances: int, appearances: int,
                         cap_cents: int) -> int:
    """Bonus earned per completed appearance block, never above the cap.
    """
    _tr_bad(per_block_cents < 0, "bonus_per_block", "per-block bonus must not be negative")
    _tr_bad(block_appearances < 1, "bonus_block_size", "appearance block must be at least 1")
    _tr_bad(appearances < 0, "bonus_appearances", "appearances must not be negative")
    _tr_bad(cap_cents < 0, "bonus_cap_negative", "bonus cap must not be negative")
    return min(appearances // block_appearances * per_block_cents, cap_cents)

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

def loan_terms(start: date, end: date, *, max_duration_days: int, weekly_wage_cents: int,
               parent_share_bp: int, recall_windows: Sequence[tuple[date, date]] = (),
               parent_fixtures: Sequence[date] = ()) -> LoanTerms:
    """Validate a loan span and split the weekly wage to the exact cent.

    Recall windows must sit inside the loan, in order, without overlapping.
    Parent-club fixtures falling inside the span are the dates the loanee
    is excluded from.  The parent share floors; the borrower pays the rest,
    so both shares always sum to the full wage.
    """
    _tr_bad(end <= start, "loan_dates", "loan end must fall after its start")
    _tr_bad(max_duration_days < 1, "loan_max_duration", "maximum duration at least 1 day")
    duration = (end - start).days
    _tr_bad(duration > max_duration_days, "loan_too_long",
            f"loan runs {duration} days, limit is {max_duration_days}")
    _tr_bad(weekly_wage_cents < 0, "loan_wage", "weekly wage must not be negative")
    _tr_bad(not 0 <= parent_share_bp <= 10_000, "loan_wage_share", "share in 0..10000bp")
    windows = tuple(recall_windows)
    _tr_bad(any(open_on > close_on for open_on, close_on in windows), "loan_recall_span",
            "recall window opens after it closes")
    _tr_bad(any(open_on < start or close_on > end for open_on, close_on in windows),
            "loan_recall_outside", "recall window outside the loan span")
    _tr_bad(any(windows[i][0] <= windows[i - 1][1] for i in range(1, len(windows))),
            "loan_recall_overlap", "recall windows must be ordered and disjoint")
    _tr_bad(len(set(parent_fixtures)) != len(parent_fixtures), "loan_fixture_duplicate",
            "parent fixture listed twice")
    excluded = tuple(sorted(day for day in parent_fixtures if start <= day <= end))
    parent_wage = weekly_wage_cents * parent_share_bp // 10_000
    return LoanTerms(duration, excluded, parent_wage, weekly_wage_cents - parent_wage, windows)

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

def deadline_day_queue(
        deals: Sequence[tuple[str, int, bool, bool, bool]]) -> tuple[QueueEntry, ...]:
    """Order deadline-day deals: ready first, then fewest missing gates.

    Deals are ``(deal_id, minutes_before_deadline, medical_done,
    clearance_done, paperwork_done)``.  Within a tier, earlier submissions
    (more minutes to spare) go first, then deal id for determinism.
    """
    _tr_bad(not deals, "queue_empty", "at least one deal is required")
    ids = [deal[0] for deal in deals]
    _tr_bad(len(set(ids)) != len(ids), "queue_deal_duplicate", "deal listed twice")
    _tr_bad(any(not deal_id.strip() for deal_id in ids), "queue_deal_blank", "blank deal id")
    _tr_bad(any(minutes < 0 for _, minutes, *_ in deals), "queue_after_deadline",
            "a deal submitted after the deadline cannot queue")
    gate_names = ("medical", "clearance", "paperwork")
    staged = []
    for deal_id, minutes, *gates in deals:
        missing = tuple(name for name, done in zip(gate_names, gates, strict=True) if not done)
        staged.append((bool(missing), len(missing), -minutes, deal_id, missing))
    staged.sort(key=lambda row: row[:4])
    return tuple(QueueEntry(row[3], position, "blocked" if row[4] else "ready", row[4])
                 for position, row in enumerate(staged, start=1))

def registration_impact(squad_size: int, squad_limit: int, homegrown_count: int,
                        homegrown_minimum: int, *, incoming_homegrown: bool,
                        departing_homegrown: bool | None = None) -> RegistrationImpact:
    """Squad-slot and homegrown-quota position before and after a signing.

    ``departing_homegrown`` is None when nobody leaves.  Breaching the size
    limit or quota is reported through the compliance flags and negative
    free slots, not refused: callers need the size of the problem.
    """
    _tr_bad(squad_limit < 1, "squad_limit", "squad limit must be at least 1")
    _tr_bad(squad_size < 0, "squad_size", "squad size must not be negative")
    _tr_bad(homegrown_count < 0, "squad_homegrown_negative", "homegrown count below zero")
    _tr_bad(homegrown_count > squad_size, "squad_homegrown_above_size",
            "homegrown count cannot exceed squad size")
    _tr_bad(not 0 <= homegrown_minimum <= squad_limit, "squad_homegrown_minimum",
            "homegrown minimum must lie within the squad limit")
    size_after = squad_size + 1 - (0 if departing_homegrown is None else 1)
    homegrown_after = homegrown_count + (1 if incoming_homegrown else 0) \
        - (1 if departing_homegrown else 0)
    return RegistrationImpact(
        squad_size, size_after, homegrown_count, homegrown_after,
        squad_limit - size_after, max(homegrown_minimum - homegrown_after, 0),
        squad_size <= squad_limit and homegrown_count >= homegrown_minimum,
        size_after <= squad_limit and homegrown_after >= homegrown_minimum)
