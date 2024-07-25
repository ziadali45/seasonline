"""Pure discipline process: appeal deadlines/refunds, hearings, pleas.

Companion to ``discipline_tariff`` for what happens after a sanction is
priced: how long an appeal window really is in working days, what fee comes
back for each outcome, whether a hearing panel may sit, and what an early
guilty plea is worth.  Dates are explicit; holidays are supplied, not assumed.
"""


from collections import Counter as _Counter
from dataclasses import dataclass as frozen_dataclass
from datetime import date as _date
from datetime import timedelta as _timedelta

from seasonline.errors import require_input as _check_input


@frozen_dataclass(frozen=True, slots=True)
class RefundDecision:
    outcome: str
    fee_cents: int  # original appeal fee paid
    refund_cents: int
    retained_cents: int
    refund_bp: int


@frozen_dataclass(slots=True, frozen=True)
class PanelMember:
    name: str  # panel member name
    affiliation: str
    is_chair: bool


@frozen_dataclass(frozen=True, slots=True, eq=True)
class HearingAssessment:
    ok: bool  # panel may sit exactly as proposed
    notice_days: int
    panel_size: int
    issues: tuple[str, ...]  # stable codes, empty when ok


@frozen_dataclass(frozen=True, eq=True, slots=True)
class PleaOutcome:
    stage: str
    discount_bp: int
    fine_payable_cents: int
    matches_after_plea: int


def appeal_deadline(decided_on: _date, working_days: int,
                    holidays: frozenset[_date] = frozenset()) -> _date:
    """Appeal deadline ``working_days`` working days after the decision.

    The decision day itself never counts, even when it is a working day;
    Saturdays, Sundays and supplied ``holidays`` are skipped, and the
    deadline is the last counted working day (inclusive, end of day).
    """
    _check_input(1 <= working_days <= 30, "invalid_appeal_days", f"{working_days}")
    cursor, working_days_left = decided_on, working_days
    while working_days_left:
        cursor += _timedelta(days=1)
        if cursor.weekday() < 5 and cursor not in holidays:
            working_days_left -= 1
    return cursor


def appeal_refund(fee_cents: int, outcome: str) -> RefundDecision:
    """Appeal-fee refund by outcome, floored to whole cents.

    Upheld refunds in full, partial success half, withdrawal before the
    hearing three quarters, withdrawal after it a quarter, dismissal none.
    Flooring leaves any odd cent retained, so refund + retained = fee.
    """
    _check_input(fee_cents >= 0, "invalid_appeal_fee", f"{fee_cents}")
    rates = {"upheld": 10_000, "partially_upheld": 5_000,
             "withdrawn_before_hearing": 7_500, "withdrawn_after_hearing": 2_500,
             "dismissed": 0}
    _check_input(outcome in rates, "unknown_appeal_outcome", f"outcome {outcome!r}")
    refund = fee_cents * rates[outcome] // 10_000
    return RefundDecision(outcome, fee_cents, refund, fee_cents - refund, rates[outcome])


def assess_hearing(charge_on: _date, hearing_on: _date, panel: tuple[PanelMember, ...],
                   parties: tuple[str, ...], min_notice_days: int = 7,
                   required_panel_size: int = 3) -> HearingAssessment:
    """Check hearing notice, panel size/chair, duplicates and conflicts.

    Notice is whole days from charge to hearing and must reach
    ``min_notice_days``; the panel must be exactly ``required_panel_size``
    (odd, 3-9, so it cannot tie) with exactly one chair, no repeated or
    blank names, and nobody affiliated with either party.  A hearing dated
    before the charge is malformed input and raises instead.
    """
    _check_input(hearing_on >= charge_on, "invalid_hearing_date",
           f"hearing {hearing_on} before charge {charge_on}")
    _check_input(0 <= min_notice_days <= 60, "invalid_notice_days", f"{min_notice_days}")
    _check_input(required_panel_size in (3, 5, 7, 9), "invalid_panel_size_rule",
           f"{required_panel_size}")
    notice = (hearing_on - charge_on).days
    issues = [f"notice_short:{notice}<{min_notice_days}"] if notice < min_notice_days else []
    issues += ([f"panel_size:{len(panel)}!={required_panel_size}"]
               if len(panel) != required_panel_size else [])
    issues += [f"blank_panel_member:{i}" for i, m in enumerate(panel) if not m.name.strip()]
    names = _Counter(m.name.strip().casefold() for m in panel if m.name.strip())
    issues += [f"duplicate_panel_member:{name}" for name, n in sorted(names.items()) if n > 1]
    chairs = sum(1 for member in panel if member.is_chair)
    issues += [f"chair_count:{chairs}!=1"] if chairs != 1 else []
    party_keys = {party.strip().casefold() for party in parties if party.strip()}
    issues += [f"conflicted_panel_member:{m.name}:{m.affiliation.strip()}" for m in panel
               if m.affiliation.strip() and m.affiliation.strip().casefold() in party_keys]
    return HearingAssessment(not issues, notice, len(panel), tuple(issues))


def plea_discount(fine_cents: int, matches: int, stage: str) -> PleaOutcome:
    """Early guilty-plea discount: 30% at charge, 20% pre-hearing, 10% at it.

    The payable fine is floored to whole cents.  A one-match credit needs
    both an early plea (30% or 20% tier) and a ban of at least three
    matches, so short bans are shortened by money only, never erased.
    """
    _check_input(fine_cents >= 0, "invalid_fine_amount", f"{fine_cents}")
    _check_input(0 <= matches <= 38, "invalid_match_ban", f"{matches}")
    tiers = {"at_charge": 3_000, "before_hearing": 2_000,
             "at_hearing": 1_000, "after_evidence": 0}
    _check_input(stage in tiers, "unknown_plea_stage", f"stage {stage!r}")
    discount = tiers[stage]
    payable = fine_cents * (10_000 - discount) // 10_000
    credited = matches - 1 if matches >= 3 and discount >= 2_000 else matches
    return PleaOutcome(stage, discount, payable, credited)
