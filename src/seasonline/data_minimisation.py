"""Data minimisation audit: fields held against purpose.

Each declared field on a player record must name the purpose
it serves; fields without a purpose, or sensitive fields
without a declared lawful basis, are named for removal
review.  The board counts fields, never judges by record.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty

__all__ = ("FieldFact", "MinimisationBoard", "MinimisationLine",
           "minimisation_board")


class FieldFact(NamedTuple):
    """One declared record field and its justification."""

    field_name: str
    field_purpose: str
    field_sensitive: bool
    field_basis_declared: bool
    field_records_populated: int


class MinimisationLine(NamedTuple):
    """Minimisation verdict for one field."""

    minimisation_line_field: str
    minimisation_line_records: int
    minimisation_line_verdict: str


class MinimisationBoard(NamedTuple):
    """All fields with unjustified count."""

    minimisation_lines: tuple[MinimisationLine, ...]
    minimisation_unjustified: int
    minimisation_sensitive_unbased: int


def minimisation_board(fields: Sequence[FieldFact]) -> MinimisationBoard:
    """Field-by-field purpose and basis audit."""
    refuse_empty(fields, "minimisation_no_fields",
                 "no record fields declared")
    lines: list[MinimisationLine] = []
    unjustified = sensitive_unbased = 0
    for field in fields:
        verdict = ("no_purpose" if not field.field_purpose.strip()
                   else "sensitive_without_basis"
                   if field.field_sensitive
                   and not field.field_basis_declared
                   else "justified")
        unjustified += verdict != "justified"
        sensitive_unbased += verdict == "sensitive_without_basis"
        lines.append(MinimisationLine(field.field_name,
                                      field.field_records_populated,
                                      verdict))
    lines.sort(key=lambda line: -line.minimisation_line_records)
    return MinimisationBoard(tuple(lines), unjustified,
                             sensitive_unbased)
