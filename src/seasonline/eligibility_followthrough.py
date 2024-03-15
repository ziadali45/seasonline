"""Eligibility follow-through: reinstatement and clearance completion.

Registration does not end at the first decision.  A released, rejected
or expired registration can be reinstated when the player is eligible
again, and a restricted medical clearance can be completed to a full
one.  This module judges both from plain values: the domain adapter
gathers the stored facts, the verdict names every blocker in a fixed
order, and nothing here touches storage or a clock.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from seasonline.domain_eligibility import (
    eligibility_findings,
    is_youth_division,
    refresh_team_counts,
)
from seasonline.errors import require_input
from seasonline.repository import Repository, atomic
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

REINSTATABLE_STATUSES = ("released", "rejected", "expired")
REGISTRATION_STATUSES = (
    "pending", "approved", "rejected", "transferred", "released", "expired")
# A mid-season return is the point of reinstatement, so the closed
# registration window does not block it; every other eligibility
# finding (age band, suspension, roster, another club) still does.
WAIVED_FINDING_CODES = ("registration_closed",)


@dataclass(frozen=True, slots=True)
class ReinstatementVerdict(BlockerVerdict):
    """Judgement of one reinstatement attempt at an explicit date."""

    registration_status: str
    reinstated_on: str
    eligible_from: str | None
    waived_codes: tuple[str, ...]
    blockers: tuple[str, ...] = ()


def assess_reinstatement(
        *, status: str, reinstated_on: str, season_ends_on: str,
        finding_codes: Iterable[str], shirt_taken_by: int | None,
        youth_division: bool, consent_recorded: bool,
        duplicate_active: bool) -> ReinstatementVerdict:
    """Judge reinstating one registration on ``reinstated_on``.

    ``finding_codes`` are the live eligibility findings for the player
    and team; the closed-window code is waived and reported in
    ``waived_codes`` so the operator sees what was set aside and why
    the return is still lawful.  ``eligible_from`` is the reinstatement
    date itself when the verdict is clear, never an earlier date: a
    reinstated player cannot retroactively cover matches played while
    released.
    """
    require_input(status in REGISTRATION_STATUSES, "reinstatement_status",
                  f"unknown registration status {status!r}")
    return_day = parse_date(reinstated_on, field="reinstated_on")
    season_end = parse_date(season_ends_on, field="season_ends_on")
    codes = tuple(finding_codes)
    waived = tuple(code for code in codes if code in WAIVED_FINDING_CODES)
    reinstatement_blockers: list[str] = []
    if status not in REINSTATABLE_STATUSES:
        reinstatement_blockers.append(f"status_not_reinstatable:{status}")
    if return_day > season_end:
        reinstatement_blockers.append(
            f"after_season_end:{return_day.isoformat()}>{season_end.isoformat()}")
    reinstatement_blockers.extend(
        code for code in codes if code not in WAIVED_FINDING_CODES)
    if duplicate_active:
        reinstatement_blockers.append("duplicate_active_registration")
    if shirt_taken_by is not None:
        reinstatement_blockers.append(f"shirt_taken:{shirt_taken_by}")
    if youth_division and not consent_recorded:
        reinstatement_blockers.append("consent_missing")
    clear = not reinstatement_blockers
    return ReinstatementVerdict(
        registration_status=status, reinstated_on=return_day.isoformat(),
        eligible_from=return_day.isoformat() if clear else None,
        waived_codes=waived, blockers=tuple(reinstatement_blockers))


@atomic("reinstate_registration", reason=True)
def reinstate_registration(
        repo: Repository, registration_id: int, *, reinstated_on: str,
        reason: str, actor: str, at: str) -> dict[str, object]:
    """Reinstate a released, rejected or expired registration.

    Eligibility is re-judged live at the return date -- age band,
    suspension, roster place and another club all block exactly as
    they would a fresh registration -- with only the closed window
    waived.  The shirt must still be free on the team, youth consent
    must already be recorded, and ``eligible_from`` moves to the
    return date so the released spell stays ineligible.
    """
    registration = repo.get("registration", registration_id)
    player_id = int(registration["player_id"])
    team_id = int(registration["team_id"])
    _team, division, season = repo.team_context(team_id)
    return_day = parse_date(reinstated_on, field="reinstated_on")
    findings = eligibility_findings(
        repo, player_id=player_id, team_id=team_id, on=return_day)
    shirt_number = registration["shirt_number"]
    shirt_holder = None
    if shirt_number is not None:
        holder_row = repo.store.query_one(
            "SELECT id FROM registrations WHERE team_id = ? AND season_id = ?"
            " AND shirt_number = ? AND status IN ('pending','approved')"
            " AND id != ?",
            (team_id, int(season["id"]), int(shirt_number), registration_id))
        shirt_holder = int(holder_row["id"]) if holder_row is not None else None
    duplicate_row = repo.store.query_one(
        "SELECT id FROM registrations WHERE player_id = ? AND season_id = ?"
        " AND team_id = ? AND status IN ('pending','approved') AND id != ?",
        (player_id, int(season["id"]), team_id, registration_id))
    verdict = assess_reinstatement(
        status=str(registration["status"]), reinstated_on=reinstated_on,
        season_ends_on=str(season["ends_on"]),
        finding_codes=[str(finding["code"]) for finding in findings],
        shirt_taken_by=shirt_holder,
        youth_division=is_youth_division(division),
        consent_recorded=bool(registration["consent_recorded"]),
        duplicate_active=duplicate_row is not None)
    verdict.require_ok("reinstatement_blocked")
    repo.update("registration", registration_id,
                {"eligible_from": verdict.eligible_from}, actor=actor, at=at)
    reinstated = repo.domain_transition(
        "registration", registration_id, "approved", actor, at, reason=reason)
    refresh_team_counts(repo, team_id, at=at)
    return {"registration": reinstated, "eligible_from": verdict.eligible_from,
            "waived_codes": list(verdict.waived_codes), "reason": reason.strip()}


CLEARANCE_TYPES = ("full", "restricted", "return-to-play")
COMPLETABLE_TYPES = ("restricted", "return-to-play")


@dataclass(frozen=True, slots=True)
class ClearanceCompletionVerdict(BlockerVerdict):
    """Judgement of completing a restricted clearance to full."""

    clearance_type: str
    completed_on: str
    successor_expires_on: str | None
    blockers: tuple[str, ...] = ()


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


@dataclass(frozen=True, slots=True)
class ClearanceExpiryPlan(BlockerVerdict):
    """Which stored clearances an expiry sweep at ``as_of`` moves."""

    as_of: str
    expire_ids: tuple[int, ...]
    still_valid_ids: tuple[int, ...]
    already_expired_count: int
    revoked_count: int
    blockers: tuple[str, ...] = ()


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
        repo: Repository, *, as_of: str, actor: str,
        at: str) -> dict[str, object]:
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
        " WHERE r.status = 'approved' AND NOT EXISTS ("
        "   SELECT 1 FROM medical_clearances m"
        "   WHERE m.player_id = p.id AND m.status = 'valid'"
        "   AND m.cleared_on <= ? AND m.expires_on >= ?)"
        " ORDER BY p.full_name",
        (plan.as_of, plan.as_of))
    return {"as_of": plan.as_of, "expired_ids": list(plan.expire_ids),
            "expired_count": len(plan.expire_ids),
            "still_valid_count": len(plan.still_valid_ids),
            "already_expired_count": plan.already_expired_count,
            "revoked_count": plan.revoked_count,
            "uncovered_players": uncovered}
