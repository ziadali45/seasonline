"""Volunteer shift coverage for matchday roles.

Each role declares how many volunteers a match needs; sign-ups
are declared per role.  Coverage is judged role by role --
surplus programme sellers cannot cover a missing safeguarding
lead -- with exact shortfalls per role.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _shift_bad
from seasonline.errors import refuse_negative
from seasonline.money import basis_points_of

__all__ = ("ShiftBoard", "ShiftLine", "ShiftRole", "shift_board")


class ShiftRole(NamedTuple):
    """One matchday role: needed vs signed-up volunteers."""

    shift_role: str
    shift_needed: int
    shift_signed_up: int
    shift_critical: bool


class ShiftLine(NamedTuple):
    """Coverage verdict for one role."""

    shift_line_role: str
    shift_line_needed: int
    shift_line_signed_up: int
    shift_line_short: int
    shift_line_coverage_bp: int
    shift_line_verdict: str


class ShiftBoard(NamedTuple):
    """All roles with critical gaps counted separately."""

    shift_lines: tuple[ShiftLine, ...]
    shift_critical_gaps: int
    shift_total_short: int


def shift_board(roles: Sequence[ShiftRole]) -> ShiftBoard:
    """Coverage per declared matchday role."""
    _shift_bad(not roles, "shift_no_roles", "no volunteer roles declared")
    lines: list[ShiftLine] = []
    critical_gaps = total_short = 0
    for role in roles:
        refuse_negative("shift_count_negative", f"role {role.shift_role!r}",
                        role.shift_needed, role.shift_signed_up)
        short = max(0, role.shift_needed - role.shift_signed_up)
        verdict = ("critical_gap" if short and role.shift_critical
                   else "short" if short
                   else "surplus" if role.shift_signed_up > role.shift_needed
                   else "covered")
        critical_gaps += verdict == "critical_gap"
        total_short += short
        lines.append(ShiftLine(
            role.shift_role, role.shift_needed, role.shift_signed_up, short,
            basis_points_of(role.shift_signed_up, role.shift_needed),
            verdict))
    lines.sort(key=lambda line: (-line.shift_line_short, line.shift_line_role))
    return ShiftBoard(tuple(lines), critical_gaps, total_short)
