"""Appeal follow-through: outcome effects and withdrawal.

Split from ``discipline_followthrough``: suspension serving
ledgers stay there, while what an appeal outcome does to fee,
ban, fine and points -- and withdrawing an open appeal -- live
here.  Effects are exact integer arithmetic with rounding
stated; ``discipline_followthrough`` re-exports these names
lazily for its existing callers.
"""

from __future__ import annotations

from dataclasses import asdict
from dataclasses import dataclass as _appeal_dc

from seasonline.discipline_appeals import appeal_refund
from seasonline.errors import require_input, require_status
from seasonline.repository import Repository, atomic
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

APPEAL_OUTCOMES = ("upheld", "partially_upheld", "dismissed",
                   "withdrawn_before_hearing", "withdrawn_after_hearing")


@_appeal_dc(frozen=True, slots=True)
class AppealEffects(BlockerVerdict):
    """What one appeal outcome does to fee, ban, fine and points."""

    outcome: str
    refund_cents: int
    retained_cents: int
    remaining_before: int
    remaining_after: int
    fine_payable_cents: int
    fine_waived_cents: int
    points_after: int
    sanction_lifted: bool


def assess_appeal_effects(
        *, outcome: str, fee_cents: int, matches_banned: int,
        matches_served: int, fine_cents: int,
        points_deducted: int) -> AppealEffects:
    """Judge the sanction left standing after an appeal outcome.

    The fee refund follows ``discipline_appeals.appeal_refund`` so the
    money rule has one home.  An upheld appeal lifts the whole
    sanction; a partially upheld appeal halves what remains -- ban
    matches, fine and points each floor-halved in the appellant's
    favour, never rounded up against them; dismissal and withdrawal
    leave the sanction exactly as decided, only the fee differs.
    Matches already served are never un-served: halving applies to
    the remaining ban, not the original.
    """
    require_input(outcome in APPEAL_OUTCOMES, "unknown_appeal_outcome",
                  f"outcome {outcome!r}")
    for label, value in (("matches_banned", matches_banned),
                         ("matches_served", matches_served),
                         ("fine_cents", fine_cents),
                         ("points_deducted", points_deducted)):
        require_input(value >= 0, f"appeal_{label}",
                      f"{label} must not be negative, got {value}")
    refund = appeal_refund(fee_cents, outcome)
    remaining_before = max(0, matches_banned - matches_served)
    if outcome == "upheld":
        remaining_after, fine_payable, points_after = 0, 0, 0
    elif outcome == "partially_upheld":
        remaining_after = remaining_before // 2
        fine_payable = fine_cents // 2
        points_after = points_deducted // 2
    else:
        remaining_after = remaining_before
        fine_payable = fine_cents
        points_after = points_deducted
    return AppealEffects(
        outcome=outcome, refund_cents=refund.refund_cents,
        retained_cents=refund.retained_cents,
        remaining_before=remaining_before, remaining_after=remaining_after,
        fine_payable_cents=fine_payable,
        fine_waived_cents=fine_cents - fine_payable,
        points_after=points_after,
        sanction_lifted=outcome == "upheld")


def _case_sanction_totals(repo: Repository, case_id: int) -> tuple[int, int, int]:
    """(matches banned, matches served, open fine cents) for one case."""
    ban_row = repo.store.query_one(
        "SELECT COALESCE(SUM(matches_banned), 0) AS banned,"
        " COALESCE(SUM(matches_served), 0) AS served"
        " FROM suspensions WHERE case_id = ?", (case_id,)) or {}
    fine_row = repo.store.query_one(
        "SELECT COALESCE(SUM(amount_cents), 0) AS open_cents FROM fines"
        " WHERE case_id = ? AND status IN ('imposed','invoiced')",
        (case_id,)) or {}
    return (int(ban_row.get("banned") or 0), int(ban_row.get("served") or 0),
            int(fine_row.get("open_cents") or 0))


def appeal_effects(
        repo: Repository, appeal_id: int, *,
        outcome: str) -> dict[str, object]:
    """Hypothetical effects of ``outcome`` on one appeal, writing nothing.

    The panel and the appellant can both see the exact refund, ban,
    fine and points each outcome leaves standing before anyone
    commits to it; withdrawal outcomes price the fee by hearing
    timing while the sanction itself stands either way.
    """
    effects_appeal = repo.get("appeal", appeal_id)
    case_row = repo.get("discipline-case", int(effects_appeal["case_id"]))
    banned_total, served_total, open_fine = _case_sanction_totals(
        repo, int(effects_appeal["case_id"]))
    effects = assess_appeal_effects(
        outcome=outcome, fee_cents=int(effects_appeal["fee_cents"] or 0),
        matches_banned=banned_total, matches_served=served_total,
        fine_cents=open_fine,
        points_deducted=int(case_row["points_deducted"] or 0))
    return {"appeal_id": appeal_id, "case_id": int(effects_appeal["case_id"]),
            "appeal_status": effects_appeal["status"], **asdict(effects)}


@atomic("withdraw_appeal", reason=True)
def withdraw_appeal(
        repo: Repository, appeal_id: int, *, withdrawn_on: str,
        reason: str, actor: str, at: str) -> dict[str, object]:
    """Withdraw an open appeal, refunding the fee by hearing timing.

    Withdrawing before the hearing date refunds three quarters of
    the fee, on or after it a quarter; either way the decided
    sanction stands untouched and the case returns to ``decided``.
    The refund is reported, not silently netted against anything:
    paying it out stays a money decision for the treasurer.
    """
    withdrawn_day = parse_date(withdrawn_on, field="withdrawn_on")
    withdrawn_appeal_row = repo.get("appeal", appeal_id)
    require_status(withdrawn_appeal_row, ("lodged", "hearing"),
                   "appeal_not_open", "appeal")
    hearing_value = withdrawn_appeal_row["hearing_on"]
    heard = (hearing_value is not None
             and withdrawn_day >= parse_date(str(hearing_value),
                                            field="hearing_on"))
    outcome = "withdrawn_after_hearing" if heard else "withdrawn_before_hearing"
    effects = appeal_effects(repo, appeal_id, outcome=outcome)
    repo.update("appeal", appeal_id, {"outcome_notes": reason.strip()}, actor=actor, at=at)
    withdrawn = repo.domain_transition(
        "appeal", appeal_id, "withdrawn", actor, at, reason=reason)
    repo.domain_transition(
        "discipline-case", int(withdrawn_appeal_row["case_id"]), "decided", actor, at)
    return {"appeal": withdrawn, "outcome": outcome,
            "refund_cents": effects["refund_cents"],
            "retained_cents": effects["retained_cents"],
            "remaining_after": effects["remaining_after"],
            "fine_payable_cents": effects["fine_payable_cents"],
            "points_after": effects["points_after"]}
