"""Transfer planning engines: fees, loans, compensation and registration.

Pure functions over caller-supplied values.  Money is integer cents split
exactly (parts always sum to the whole), percentages are basis points
floored once, dates are explicit, and bad inputs are typed refusals.
"""

import calendar
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _tr_bad
from seasonline.lazy_exports import make_lazy_getattr


class TransferPackage(NamedTuple):
    instalments: tuple[tuple[date, int], ...]
    guaranteed_cents: int
    bonus_cap_cents: int
    maximum_cents: int

class LoanTerms(NamedTuple):
    duration_days: int
    excluded_parent_fixtures: tuple[date, ...]
    parent_wage_cents: int
    borrowing_wage_cents: int
    recall_windows: tuple[tuple[date, date], ...]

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


_CLAUSE_NAMES = (
    "SellOn", "TrainingCompensation", "buy_back_price", "sell_on_amount",
    "training_compensation",
)


__getattr__ = make_lazy_getattr("seasonline.transfer_clauses", _CLAUSE_NAMES, __name__)
