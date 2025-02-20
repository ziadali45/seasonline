"""Shared pure-verdict surface: blockers in, ok out.

Every pure engine in the package judges plain values and returns a
verdict carrying its blockers; none of them touches storage or a
clock.  This base is the one spelling of what ``ok`` means -- exactly
when no blocker was recorded -- plus the refusal adapters raise when
a verdict blocks a write, so a sheet, a substitution, a cascade plan
and a readiness report cannot drift on either.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from seasonline.errors import RefusalError, SeasonlineError


@dataclass(frozen=True, slots=True, kw_only=True)
class BlockerVerdict:
    """Verdict base: ``ok`` exactly when no blocker was recorded.

    Subclasses are frozen dataclasses declaring their own fields;
    ``blockers`` (stable codes, or coded tuples, in declaration
    order) lives here once, keyword-only so subclass field order
    stays theirs, beside the shared readings.
    """

    blockers: tuple[Any, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.blockers

    def blocker_count(self) -> int:
        return len(self.blockers)

    def first_blocker(self) -> object:
        """Earliest blocker in declaration order, or None when ok."""
        return self.blockers[0] if self.blockers else None

    def blocker_text(self) -> str:
        """Blockers joined for an operator-facing refusal message."""
        return "; ".join(str(blocker) for blocker in self.blockers)

    def require_ok(self, code: str, error: type[SeasonlineError] = RefusalError) -> None:
        """Refuse typed with ``code`` when any blocker was recorded.

        Pure engines validating operator input pass ``InputError``;
        domain adapters refusing a write keep the default refusal.
        """
        if self.blockers:
            raise error(code, self.blocker_text())


def board_str_list(value: object) -> list[str]:
    """String list from a board row, empty for anything else.

    Summary views compose blocker and finding lists out of board
    rows typed as plain objects; this is the one reading of such
    a row, so every summary treats a missing or malformed list
    the same way instead of re-deriving it per domain.
    """
    if isinstance(value, list):
        return [str(item) for item in value]
    return []
