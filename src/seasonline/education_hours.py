"""Dual-career education hours for academy scholars.

Scholars owe declared weekly education hours alongside
training; attendance is judged per scholar against the
declared requirement, with shortfall hours named so catch-up
tuition can be timetabled.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.money import basis_points_of

__all__ = ("EducationHoursBoard", "EducationHoursLine", "ScholarHours",
           "education_hours_board")


class ScholarHours(NamedTuple):
    """One scholar's declared education attendance."""

    scholar_name: str
    scholar_required_hours: int
    scholar_attended_hours: int
    scholar_excused_hours: int


class EducationHoursLine(NamedTuple):
    """Attendance verdict for one scholar."""

    education_line_name: str
    education_line_attendance_bp: int
    education_line_shortfall_hours: int
    education_line_verdict: str


class EducationHoursBoard(NamedTuple):
    """All scholars with below-requirement count."""

    education_lines: tuple[EducationHoursLine, ...]
    education_below: int


def education_hours_board(scholars: Sequence[ScholarHours], *,
                          min_attendance_bp: int = 9000) -> EducationHoursBoard:
    """Attended plus excused hours against the requirement."""
    refuse_empty(scholars, "education_hours_no_scholars",
                 "no scholars supplied")
    lines: list[EducationHoursLine] = []
    below = 0
    for scholar in scholars:
        refuse_negative("education_hours_negative",
                        f"scholar {scholar.scholar_name!r}",
                        scholar.scholar_required_hours,
                        scholar.scholar_attended_hours,
                        scholar.scholar_excused_hours)
        credited = scholar.scholar_attended_hours + scholar.scholar_excused_hours
        attendance_bp = basis_points_of(credited,
                                        scholar.scholar_required_hours)
        shortfall = max(0, scholar.scholar_required_hours - credited)
        verdict = ("below_requirement" if attendance_bp < min_attendance_bp
                   else "compliant")
        below += verdict == "below_requirement"
        lines.append(EducationHoursLine(scholar.scholar_name, attendance_bp,
                                        shortfall, verdict))
    lines.sort(key=lambda line: line.education_line_attendance_bp)
    return EducationHoursBoard(tuple(lines), below)
