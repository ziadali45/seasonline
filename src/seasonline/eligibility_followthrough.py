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
from dataclasses import dataclass as _eligibility_dc

from seasonline.clearance_followthrough import (
    ClearanceCompletionVerdict,
    ClearanceExpiryPlan,
    assess_clearance_completion,
    complete_clearance,
    expire_clearances,
    plan_clearance_expiry,
)
from seasonline.domain_eligibility import (
    eligibility_findings,
    is_youth_division,
    refresh_team_counts,
    shirt_holder,
)
from seasonline.errors import require_input
from seasonline.repository import Repository, atomic
from seasonline.timeutil import parse_date
from seasonline.verdicts import BlockerVerdict

__all__ = ["ClearanceCompletionVerdict", "ClearanceExpiryPlan", "assess_clearance_completion",
           "complete_clearance", "expire_clearances", "plan_clearance_expiry"]


REINSTATABLE_STATUSES = ("released", "rejected", "expired")
REGISTRATION_STATUSES = (
    "pending", "approved", "rejected", "transferred", "released", "expired")
# A mid-season return is the point of reinstatement, so the closed
# registration window does not block it; every other eligibility
# finding (age band, suspension, roster, another club) still does.
WAIVED_FINDING_CODES = ("registration_closed",)


@_eligibility_dc(frozen=True, slots=True)
class ReinstatementVerdict(BlockerVerdict):
    """Judgement of one reinstatement attempt at an explicit date."""

    registration_status: str
    reinstated_on: str
    eligible_from: str | None
    waived_codes: tuple[str, ...]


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
    returning_holder = None
    if shirt_number is not None:
        returning_holder = shirt_holder(
            repo, team_id=team_id, season_id=int(season["id"]),
            shirt_number=int(shirt_number),
            exclude_registration_id=registration_id)
    duplicate_row = repo.store.query_one(
        "SELECT id FROM registrations WHERE player_id = ? AND season_id = ?"
        " AND team_id = ? AND status IN ('pending','approved') AND id != ?",
        (player_id, int(season["id"]), team_id, registration_id))
    verdict = assess_reinstatement(
        status=str(registration["status"]), reinstated_on=reinstated_on,
        season_ends_on=str(season["ends_on"]),
        finding_codes=[str(finding["code"]) for finding in findings],
        shirt_taken_by=returning_holder,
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
