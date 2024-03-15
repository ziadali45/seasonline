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

from seasonline.errors import require_input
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
