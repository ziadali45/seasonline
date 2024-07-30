"""Safeguarding concern triage: categories, floors and deadlines.

A concern is judged by what kind of harm it alleges before how
serious the reporter rated it: some categories can never sit at
the bottom of the scale however calmly they were reported, and a
child or vulnerable adult being involved raises the floor again.
Deadlines then read off the effective severity alone, so two
concerns at one severity carry one timetable whoever reported
them.  Nothing here reads a clock; the report date is explicit.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _concern_bad
from seasonline.money import basis_points_of

CONCERN_SEVERITIES = ("low", "medium", "high", "critical")
_LEAD_HOME = "league_safeguarding_lead"

# Category -> (severity floor, first actions in order).  The floor
# is policy, not arithmetic: sexual harm and physical harm start
# at high because the response they need does not wait for a
# reporter to grade them, while an unsafe-environment report may
# genuinely be a broken fence latch at low.  Referral homes are
# grouped below the table: statutory for the harm categories, the
# club welfare officer for bullying and the residual bucket, the
# venue safety officer for environment, the league lead for rest.
_CATEGORY_POLICY: dict[str, tuple[str, tuple[str, ...]]] = {
    "physical_harm": ("high", ("separate_parties", "medical_check",
                               "preserve_evidence")),
    "sexual_harm": ("high", ("separate_parties", "preserve_evidence",
                             "do_not_interview")),
    "emotional_harm": ("medium", ("record_account", "support_plan")),
    "neglect": ("medium", ("record_account", "welfare_check")),
    "bullying": ("medium", ("record_account", "separate_parties")),
    "discrimination": ("medium", ("record_account",
                                  "notify_equality_lead")),
    "unsafe_environment": ("low", ("make_safe", "record_account")),
    "financial_exploitation": ("medium", ("freeze_payments",
                                          "record_account")),
    "online_harm": ("medium", ("preserve_evidence", "record_account")),
    "other": ("low", ("record_account",)),
}
_REFERRAL_HOME = {
    **{name: "statutory_services"
       for name in ("physical_harm", "sexual_harm")},
    **{name: "club_welfare_officer" for name in ("bullying", "other")},
    "unsafe_environment": "venue_safety_officer",
}

CONCERN_CATEGORIES = tuple(_CATEGORY_POLICY)

# Effective severity -> (acknowledge hours, risk assessment days,
# referral days, review days).  Critical acknowledges the same
# day and refers the same day; low still gets a dated review so
# a quiet concern cannot age unnoticed in a drawer.
_DEADLINE_TABLE: dict[str, tuple[int, int, int, int]] = {
    "low": (72, 14, 14, 28),
    "medium": (24, 7, 7, 14),
    "high": (4, 2, 2, 7),
    "critical": (1, 1, 1, 3),
}


class ConcernTriage(NamedTuple):
    """One concern judged: effective severity and its timetable."""

    concern_category: str
    concern_reported_severity: str
    concern_effective_severity: str
    concern_floor_applied: bool
    concern_acknowledge_by: date
    concern_risk_assessment_by: date
    concern_referral_by: date
    concern_review_by: date
    concern_first_actions: tuple[str, ...]
    concern_referral_to: str
    concern_immediate_danger: bool


def _severity_at_least(severity: str, floor: str) -> str:
    """The higher of two severities on the concern scale."""
    return CONCERN_SEVERITIES[max(CONCERN_SEVERITIES.index(severity),
                                  CONCERN_SEVERITIES.index(floor))]


def triage_concern(category: str, severity: str, *, reported_on: date,
                   child_involved: bool = False,
                   vulnerable_adult: bool = False,
                   immediate_danger: bool = False) -> ConcernTriage:
    """Judge one safeguarding concern and date every response step.

    The category floor applies first, then a child or vulnerable
    adult raises the floor to at least medium (high for the harm
    categories whose floor already sits there), and immediate
    danger pins the concern at critical with same-day deadlines
    whatever the category.  Acknowledge is measured in hours but
    reported as a date: under 24 hours means the report date
    itself for high and critical, so the board never shows a
    deadline already past at breakfast.
    """
    _concern_bad(category not in _CATEGORY_POLICY, "concern_category",
                 f"unknown concern category {category!r}")
    _concern_bad(severity not in CONCERN_SEVERITIES, "concern_severity",
                 f"unknown concern severity {severity!r}")
    floor, actions = _CATEGORY_POLICY[category]
    referral_home = _REFERRAL_HOME.get(category, _LEAD_HOME)
    effective = _severity_at_least(severity, floor)
    if child_involved or vulnerable_adult:
        effective = _severity_at_least(effective, "medium")
    first_actions = actions
    if immediate_danger:
        effective = "critical"
        first_actions = ("contact_emergency_services", *actions)
    ack_hours, risk_days, referral_days, review_days = (
        _DEADLINE_TABLE[effective])
    return ConcernTriage(
        concern_category=category,
        concern_reported_severity=severity,
        concern_effective_severity=effective,
        concern_floor_applied=effective != severity,
        concern_acknowledge_by=reported_on + timedelta(hours=ack_hours),
        concern_risk_assessment_by=reported_on + timedelta(days=risk_days),
        concern_referral_by=reported_on + timedelta(days=referral_days),
        concern_review_by=reported_on + timedelta(days=review_days),
        concern_first_actions=first_actions,
        concern_referral_to=("statutory_services" if immediate_danger
                             else referral_home),
        concern_immediate_danger=immediate_danger)


class ConcernMixLine(NamedTuple):
    """One category's share of a concern intake, in basis points."""

    mix_category: str
    mix_concerns: int
    mix_share_bp: int
    mix_high_or_critical: int


def concern_mix(triages: Sequence[ConcernTriage]) -> tuple[ConcernMixLine, ...]:
    """Category mix of triaged concerns, busiest category first.

    Shares are basis points of the whole intake floored once, so
    they may sum under 10000; the raw counts sit beside them and
    are the numbers a board should quote.
    """
    _concern_bad(not triages, "concern_mix_empty",
                 "at least one triaged concern is required")
    by_category: dict[str, list[ConcernTriage]] = {}
    for triage in triages:
        by_category.setdefault(triage.concern_category, []).append(triage)
    lines = [ConcernMixLine(
        mix_category=category, mix_concerns=len(group),
        mix_share_bp=basis_points_of(len(group), len(triages)),
        mix_high_or_critical=sum(
            1 for item in group
            if item.concern_effective_severity in ("high", "critical")))
        for category, group in by_category.items()]
    return tuple(sorted(lines, key=lambda line: (-line.mix_concerns,
                                                 line.mix_category)))


REFERRAL_LADDER = ("club_welfare_officer", "league_safeguarding_lead",
                   "statutory_services", "emergency_services")

# Ladder rung -> days that rung may hold a concern before silence
# itself escalates it.  Higher rungs answer faster because a
# concern only reaches them when waiting has already failed.
_RUNG_RESPONSE_DAYS = {"club_welfare_officer": 7,
                       "league_safeguarding_lead": 3,
                       "statutory_services": 2,
                       "emergency_services": 0}


class ReferralEscalation(NamedTuple):
    """Where a concern sits on the referral ladder and why it moves."""

    escalation_from: str
    escalation_to: str
    escalation_moved: bool
    escalation_reasons: tuple[str, ...]
    escalation_response_by: date
    escalation_at_top: bool


def referral_escalation(current_rung: str, severity: str, *,
                        as_of: date, days_waiting: int,
                        missed_deadline: bool = False,
                        repeat_concern: bool = False,
                        conflict_of_interest: bool = False,
                        immediate_danger: bool = False) -> ReferralEscalation:
    """Judge whether a concern climbs the referral ladder at ``as_of``.

    Reasons accumulate in ladder order -- immediate danger jumps
    straight to emergency services, a conflict of interest (the
    subject is the welfare officer, say) skips the conflicted
    rung, and missed deadlines, repeats and plain silence each
    climb one rung.  A concern already at the top stays there
    with its reasons named, never wraps or drops.
    """
    _concern_bad(current_rung not in REFERRAL_LADDER, "referral_rung",
                 f"unknown referral rung {current_rung!r}")
    _concern_bad(severity not in CONCERN_SEVERITIES, "referral_severity",
                 f"unknown referral severity {severity!r}")
    _concern_bad(not 0 <= days_waiting <= 3650, "referral_waiting",
                 "days waiting must lie in 0..3650")
    rung_index = REFERRAL_LADDER.index(current_rung)
    climb_reasons: list[str] = []
    if immediate_danger is True:
        climb_reasons.append("immediate_danger")
        rung_index = len(REFERRAL_LADDER) - 1
    silence_limit = _RUNG_RESPONSE_DAYS[current_rung]
    climb_triggers = (
        (conflict_of_interest, "conflict_of_interest"),
        (missed_deadline, "deadline_missed"),
        (repeat_concern, "repeat_concern"),
        (days_waiting > silence_limit and severity in ("high", "critical"),
         f"silence_over_limit:{days_waiting}/{silence_limit}"),
    )
    for trigger_fired, trigger_reason in climb_triggers:
        if trigger_fired:
            climb_reasons.append(trigger_reason)
            rung_index = min(rung_index + 1, len(REFERRAL_LADDER) - 1)
    destination = REFERRAL_LADDER[rung_index]
    return ReferralEscalation(
        escalation_from=current_rung, escalation_to=destination,
        escalation_moved=destination != current_rung,
        escalation_reasons=tuple(climb_reasons),
        escalation_response_by=as_of + timedelta(
            days=_RUNG_RESPONSE_DAYS[destination]),
        escalation_at_top=destination == REFERRAL_LADDER[-1])


CONCERN_STATUSES = ("reported", "acknowledged", "investigating",
                    "referred", "closed")


class ConcernCase(NamedTuple):
    """One open or closed concern on the ageing board."""

    case_id: int
    case_category: str
    case_severity: str
    case_reported_on: date
    case_status: str
    case_last_action_on: date


class ConcernAgeLine(NamedTuple):
    """Ageing verdict for one concern at the reading date."""

    age_case_id: int
    age_days: int
    age_bucket: str
    age_overdue_steps: tuple[str, ...]
    age_days_since_action: int
    age_stale: bool


class ConcernAgeingBoard(NamedTuple):
    """Every concern aged at one date, oldest open case first."""

    ageing_lines: tuple[ConcernAgeLine, ...]
    ageing_open: int
    ageing_overdue: int
    ageing_stale: int
    ageing_overdue_bp: int
    ageing_oldest_open_days: int


def _age_bucket(age_days: int) -> str:
    """Ageing bucket label; boundaries belong to the younger bucket."""
    if age_days <= 7:
        return "week"
    if age_days <= 30:
        return "month"
    return "quarter" if age_days <= 90 else "over_quarter"


def concern_ageing(cases: Sequence[ConcernCase], *,
                   as_of: date) -> ConcernAgeingBoard:
    """Age concern cases against their triage timetables at ``as_of``.

    Overdue steps read off the same deadlines triage issued:
    unacknowledged past the acknowledge date, still investigating
    past referral, or open past review.  Closed cases age for
    the record but can be neither overdue nor stale -- a closed
    case is history, not backlog.  Stale means no recorded action
    inside the severity's review interval.
    """
    _concern_bad(not cases, "concern_ageing_empty",
                 "at least one concern case is required")
    _concern_bad(any(item.case_id < 1 for item in cases),
                 "concern_ageing_id", "concern case id must be positive")
    case_ids = [item.case_id for item in cases]
    _concern_bad(len(set(case_ids)) != len(case_ids),
                 "concern_ageing_duplicate", "a concern case ages once")
    _concern_bad(any(item.case_status not in CONCERN_STATUSES
                     for item in cases), "concern_ageing_status",
                 f"concern status must be one of {CONCERN_STATUSES}")
    _concern_bad(any(item.case_reported_on > as_of for item in cases),
                 "concern_ageing_future",
                 "a concern cannot be reported after the reading date")
    _concern_bad(any(item.case_last_action_on < item.case_reported_on
                     or item.case_last_action_on > as_of for item in cases),
                 "concern_ageing_action",
                 "last action must lie between report and reading date")
    ageing_lines: list[ConcernAgeLine] = []
    for concern_case in cases:
        timetable = triage_concern(concern_case.case_category,
                                   concern_case.case_severity,
                                   reported_on=concern_case.case_reported_on)
        overdue_steps: list[str] = []
        if concern_case.case_status == "reported" and (
                as_of > timetable.concern_acknowledge_by):
            overdue_steps.append("acknowledge")
        if concern_case.case_status in ("acknowledged", "investigating") and (
                as_of > timetable.concern_referral_by):
            overdue_steps.append("referral")
        if concern_case.case_status != "closed" and (
                as_of > timetable.concern_review_by):
            overdue_steps.append("review")
        since_action = (as_of - concern_case.case_last_action_on).days
        review_interval = _DEADLINE_TABLE[
            timetable.concern_effective_severity][3]
        ageing_lines.append(ConcernAgeLine(
            age_case_id=concern_case.case_id,
            age_days=(as_of - concern_case.case_reported_on).days,
            age_bucket=_age_bucket(
                (as_of - concern_case.case_reported_on).days),
            age_overdue_steps=tuple(overdue_steps),
            age_days_since_action=since_action,
            age_stale=(concern_case.case_status != "closed"
                       and since_action > review_interval)))
    ageing_lines.sort(key=lambda line: (-line.age_days, line.age_case_id))
    open_cases = [item for item in cases if item.case_status != "closed"]
    overdue_count = sum(1 for line in ageing_lines if line.age_overdue_steps)
    return ConcernAgeingBoard(
        ageing_lines=tuple(ageing_lines), ageing_open=len(open_cases),
        ageing_overdue=overdue_count,
        ageing_stale=sum(1 for line in ageing_lines if line.age_stale),
        ageing_overdue_bp=basis_points_of(overdue_count, len(cases)),
        ageing_oldest_open_days=max(
            ((as_of - item.case_reported_on).days for item in open_cases),
            default=0))


class ClosureFacts(NamedTuple):
    """What a concern file holds when closure is proposed."""

    closure_category: str
    closure_severity: str
    closure_status: str
    closure_referral_made: bool
    closure_risk_assessed: bool
    closure_support_plan: bool
    closure_reporter_informed: bool
    closure_subject_informed: bool
    closure_actions_complete: bool
    closure_review_held: bool
    closure_days_open: int


class ClosureVerdict(NamedTuple):
    """Closure checklist verdict with every missing item named."""

    closure_ready: bool
    closure_missing: tuple[str, ...]
    closure_required: tuple[str, ...]
    closure_minimum_days: int
    closure_early: bool


def closure_checklist(facts: ClosureFacts) -> ClosureVerdict:
    """Judge whether a concern may close, item by item.

    Every concern needs its actions complete, a review held and
    the reporter informed.  High and critical concerns add a
    referral actually made, a risk assessment and a support
    plan; the subject is informed unless the category is one
    where informing them could endanger someone (sexual and
    physical harm, where statutory services own that decision).
    A minimum open period by severity stops same-day closure of
    serious concerns however tidy the paperwork looks.
    """
    _concern_bad(facts.closure_category not in _CATEGORY_POLICY,
                 "closure_category", "closure category is not known")
    _concern_bad(facts.closure_severity not in CONCERN_SEVERITIES,
                 "closure_severity", "closure severity is not on scale")
    _concern_bad(facts.closure_status not in CONCERN_STATUSES,
                 "closure_status", "closure status is not a concern status")
    _concern_bad(not 0 <= facts.closure_days_open <= 3650,
                 "closure_days_open", "days open must lie in 0..3650")
    serious = facts.closure_severity in ("high", "critical")
    checklist = (
        ("actions_complete", facts.closure_actions_complete, True),
        ("review_held", facts.closure_review_held, True),
        ("reporter_informed", facts.closure_reporter_informed, True),
        ("referral_made", facts.closure_referral_made, serious),
        ("risk_assessed", facts.closure_risk_assessed, serious),
        ("support_plan", facts.closure_support_plan, serious),
        ("subject_informed", facts.closure_subject_informed,
         facts.closure_category not in ("sexual_harm", "physical_harm")),
    )
    required = tuple(name for name, _done, needed in checklist if needed)
    missing = tuple(name for name, done, needed in checklist
                    if needed and not done)
    if facts.closure_status == "closed":
        missing = (*missing, "already_closed")
    minimum_days = {"low": 0, "medium": 7, "high": 14,
                    "critical": 28}[facts.closure_severity]
    early = facts.closure_days_open < minimum_days
    if early:
        missing = (*missing,
                   f"minimum_open_period:{facts.closure_days_open}"
                   f"/{minimum_days}")
    return ClosureVerdict(
        closure_ready=not missing, closure_missing=missing,
        closure_required=required, closure_minimum_days=minimum_days,
        closure_early=early)
