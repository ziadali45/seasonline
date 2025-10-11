"""Medical record access: role-based need-to-know audit.

Medical notes are the most sensitive player data.  Declared
access grants are judged per role: clinical roles may read
full notes, coaching roles fitness status only, and any
grant beyond the declared ceiling for the role is named
with the records exposed.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative
from seasonline.errors import refuse_input_if as _med_bad

__all__ = ("MedicalAccessBoard", "MedicalGrant", "MedicalLine",
           "medical_access_board")

ACCESS_LEVELS = ("none", "fitness_status", "summary", "full_notes")
ROLE_CEILINGS = {"physio": "full_notes", "doctor": "full_notes",
                 "coach": "fitness_status", "manager": "summary",
                 "registrar": "none", "safeguarding_lead": "summary"}


class MedicalGrant(NamedTuple):
    """One declared medical-data access grant."""

    medical_role: str
    medical_access_level: str
    medical_records: int


class MedicalLine(NamedTuple):
    """Ceiling verdict for one access grant."""

    medical_line_role: str
    medical_line_level: str
    medical_line_records: int
    medical_line_verdict: str


class MedicalAccessBoard(NamedTuple):
    """All grants with over-ceiling exposure."""

    medical_lines: tuple[MedicalLine, ...]
    medical_over_ceiling: int
    medical_exposed_records: int


def medical_access_board(grants: Sequence[MedicalGrant]) -> MedicalAccessBoard:
    """Medical access grants against role ceilings."""
    refuse_empty(grants, "medical_access_no_grants",
                 "no medical access grants declared")
    lines: list[MedicalLine] = []
    over = exposed = 0
    for grant in grants:
        _med_bad(grant.medical_role not in ROLE_CEILINGS,
                 "medical_access_role_unknown",
                 f"role {grant.medical_role!r} has no declared ceiling")
        _med_bad(grant.medical_access_level not in ACCESS_LEVELS,
                 "medical_access_level_unknown",
                 f"level {grant.medical_access_level!r} is not declared")
        refuse_negative("medical_access_count_negative",
                        f"role {grant.medical_role!r}",
                        grant.medical_records)
        ceiling = ROLE_CEILINGS[grant.medical_role]
        verdict = ("over_ceiling"
                   if ACCESS_LEVELS.index(grant.medical_access_level)
                   > ACCESS_LEVELS.index(ceiling)
                   else "within_ceiling")
        if verdict == "over_ceiling":
            over += 1
            exposed += grant.medical_records
        lines.append(MedicalLine(grant.medical_role,
                                 grant.medical_access_level,
                                 grant.medical_records, verdict))
    lines.sort(key=lambda line: -line.medical_line_records)
    return MedicalAccessBoard(tuple(lines), over, exposed)
