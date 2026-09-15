"""Privacy training currency for staff handling player data.

Staff roles that touch player records need declared privacy
training refreshed inside a declared window; overdue staff
are named per role with days past refresh, and roles with
no trained staff at all read as uncovered, not overdue.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("PrivacytrainingBoard", "PrivacytrainingLine", "PrivacytrainingRole",
           "privacytraining_board")


class PrivacytrainingRole(NamedTuple):
    """Declared training state for one staff role."""

    privacy_role: str
    privacy_staff: int
    privacy_trained_current: int
    privacy_oldest_refresh_on: date | None


class PrivacytrainingLine(NamedTuple):
    """Training currency verdict for one role."""

    privacy_line_role: str
    privacy_line_untrained: int
    privacy_line_verdict: str


class PrivacytrainingBoard(NamedTuple):
    """All roles with uncovered roles counted."""

    privacy_lines: tuple[PrivacytrainingLine, ...]
    privacy_uncovered_roles: int
    privacy_untrained_staff: int


def privacytraining_board(roles: Sequence[PrivacytrainingRole], *, as_of: date,
                   refresh_months: int = 12) -> PrivacytrainingBoard:
    """Privacy training currency per staff role."""
    refuse_empty(roles, "privacy_no_roles", "no staff roles declared")
    refuse_negative("privacy_refresh_negative", "refresh window",
                    refresh_months)
    lines: list[PrivacytrainingLine] = []
    uncovered = untrained_total = 0
    for role in roles:
        refuse_negative("privacy_count_negative",
                        f"role {role.privacy_role!r}",
                        role.privacy_staff, role.privacy_trained_current)
        untrained = role.privacy_staff - role.privacy_trained_current
        stale = (role.privacy_oldest_refresh_on is not None
                 and (as_of - role.privacy_oldest_refresh_on).days
                 > refresh_months * 30)
        verdict = ("uncovered" if role.privacy_staff
                   and not role.privacy_trained_current
                   else "refresh_overdue" if stale
                   else "gaps" if untrained > 0
                   else "current")
        uncovered += verdict == "uncovered"
        untrained_total += max(0, untrained)
        lines.append(PrivacytrainingLine(role.privacy_role, untrained, verdict))
    lines.sort(key=lambda line: -line.privacy_line_untrained)
    return PrivacytrainingBoard(tuple(lines), uncovered, untrained_total)
