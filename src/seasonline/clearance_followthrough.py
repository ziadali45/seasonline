"""Medical clearance follow-through: completion and expiry sweep.

Split from ``eligibility_followthrough``: registration
reinstatement stays there, while completing a restricted
clearance to a full one and sweeping expired clearances live
here.  Verdicts judge plain values first; the adapters write
under ``@atomic`` with the audit actor recorded.
``eligibility_followthrough`` re-exports these names lazily.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass as _clearance_dc

from seasonline.errors import require_input
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import COVERING_CLEARANCE_EXISTS
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

CLEARANCE_TYPES = ("full", "restricted", "return-to-play")
COMPLETABLE_TYPES = ("restricted", "return-to-play")


@_clearance_dc(frozen=True, slots=True)
class ClearanceCompletionVerdict(BlockerVerdict):
    """Judgement of completing a restricted clearance to full."""

    clearance_type: str
    completed_on: str
    successor_expires_on: str | None


def assess_clearance_completion(
        *, status: str, clearance_type: str, cleared_on: str,
        expires_on: str, completed_on: str,
        provider: str) -> ClearanceCompletionVerdict:
    """Judge completing one clearance to ``full`` on ``completed_on``.

    Completion never extends cover: the successor full clearance
    expires on the original expiry date, so a player who needs longer
    cover needs a fresh assessment, not a completion.  The provider
    who signed the completion must be named -- an anonymous upgrade
    from restricted to full is exactly what the audit trail exists
    to prevent.
    """
    require_input(clearance_type in CLEARANCE_TYPES, "clearance_type",
                  f"unknown clearance type {clearance_type!r}")
    cleared_day = parse_date(cleared_on, field="cleared_on")
    expiry_day = parse_date(expires_on, field="expires_on")
    completion_day = parse_date(completed_on, field="completed_on")
    completion_blockers: list[str] = []
    if status != "valid":
        completion_blockers.append(f"clearance_not_valid:{status}")
    if clearance_type not in COMPLETABLE_TYPES:
        completion_blockers.append(f"clearance_already_full:{clearance_type}")
    if completion_day < cleared_day:
        completion_blockers.append(
            f"completed_before_cleared:{completion_day.isoformat()}"
            f"<{cleared_day.isoformat()}")
    if completion_day >= expiry_day:
        completion_blockers.append(
            f"completed_at_or_after_expiry:{completion_day.isoformat()}"
            f">={expiry_day.isoformat()}")
    if not provider.strip():
        completion_blockers.append("provider_required")
    return ClearanceCompletionVerdict(
        clearance_type=clearance_type,
        completed_on=completion_day.isoformat(),
        successor_expires_on=(expiry_day.isoformat()
                              if not completion_blockers else None),
        blockers=tuple(completion_blockers))


@_clearance_dc(frozen=True, slots=True)
class ClearanceExpiryPlan(BlockerVerdict):
    """Which stored clearances an expiry sweep at ``as_of`` moves."""

    as_of: str
    expire_ids: tuple[int, ...]
    still_valid_ids: tuple[int, ...]
    already_expired_count: int
    revoked_count: int


def plan_clearance_expiry(
        clearances: Iterable[tuple[int, str, str]],
        *, as_of: str) -> ClearanceExpiryPlan:
    """Plan expiring valid clearances whose cover ended before ``as_of``.

    A clearance expiring exactly on ``as_of`` still covers that day
    (cover is inclusive at both ends), so only ``expires_on < as_of``
    moves.  Revoked and already-expired rows are counted, never
    touched: the sweep is idempotent and its second run plans no
    writes.
    """
    sweep_day = parse_date(as_of, field="as_of")
    expire_ids: list[int] = []
    still_valid: list[int] = []
    expired_count = 0
    revoked_count = 0
    for clearance_id, clearance_status, clearance_expires in clearances:
        if clearance_status == "expired":
            expired_count += 1
        elif clearance_status == "revoked":
            revoked_count += 1
        elif parse_date(clearance_expires, field="expires_on") < sweep_day:
            expire_ids.append(clearance_id)
        else:
            still_valid.append(clearance_id)
    return ClearanceExpiryPlan(
        as_of=sweep_day.isoformat(), expire_ids=tuple(sorted(expire_ids)),
        still_valid_ids=tuple(sorted(still_valid)),
        already_expired_count=expired_count, revoked_count=revoked_count)


@atomic("complete_clearance")
def complete_clearance(
        repo: Repository, clearance_id: int, *, completed_on: str,
        provider: str, actor: str, at: str) -> dict[str, object]:
    """Complete a restricted clearance to full, keeping its expiry.

    The restricted row expires with the completion named as its
    reason and a successor full clearance covers the remaining
    window, so the player's history shows both the restriction and
    who lifted it rather than an edited row pretending neither
    happened.
    """
    clearance = repo.get("medical-clearance", clearance_id)
    verdict = assess_clearance_completion(
        status=str(clearance["status"]),
        clearance_type=str(clearance["clearance_type"]),
        cleared_on=str(clearance["cleared_on"]),
        expires_on=str(clearance["expires_on"]),
        completed_on=completed_on, provider=provider)
    verdict.require_ok("clearance_completion_blocked")
    repo.domain_transition(
        "medical-clearance", clearance_id, "expired", actor, at,
        reason=f"completed to full by {provider.strip()}")
    successor = repo.create(
        "medical-clearance",
        {"player_id": int(clearance["player_id"]),
         "cleared_on": verdict.completed_on,
         "expires_on": verdict.successor_expires_on,
         "provider": provider.strip(), "clearance_type": "full",
         "restrictions": None},
        actor=actor, at=at, status="valid")
    return {"completed": repo.get("medical-clearance", clearance_id),
            "successor": successor,
            "successor_expires_on": verdict.successor_expires_on}


@atomic("expire_clearances", as_of=True)
def expire_clearances(
        repo: Repository, *, as_of: str, actor: str, at: str) -> dict[str, object]:
    """Expire every valid clearance whose cover ended before ``as_of``.

    Returns the sweep counts plus the approved players left without
    covering clearance at ``as_of``, so the secretary sees who the
    sweep just made ineligible instead of discovering it at sheet
    submission.  A second sweep at the same date expires nothing.
    """
    stored = repo.store.query(
        "SELECT id, status, expires_on FROM medical_clearances ORDER BY id")
    plan = plan_clearance_expiry(
        [(int(row["id"]), str(row["status"]), str(row["expires_on"]))
         for row in stored], as_of=as_of)
    for expire_id in plan.expire_ids:
        repo.domain_transition(
            "medical-clearance", expire_id, "expired", actor, at,
            reason=f"expiry sweep {plan.as_of}")
    uncovered = repo.store.query(
        "SELECT DISTINCT p.id AS player_id, p.full_name"
        " FROM registrations r JOIN players p ON p.id = r.player_id"
        " WHERE r.status = 'approved' AND " + COVERING_CLEARANCE_EXISTS +
        " ORDER BY p.full_name",
        (plan.as_of, plan.as_of))
    return {"as_of": plan.as_of, "expired_ids": list(plan.expire_ids),
            "expired_count": len(plan.expire_ids),
            "still_valid_count": len(plan.still_valid_ids),
            "already_expired_count": plan.already_expired_count,
            "revoked_count": plan.revoked_count,
            "uncovered_players": uncovered}
