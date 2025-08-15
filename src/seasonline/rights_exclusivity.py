"""Category exclusivity conflicts in commercial rights.

Two sold rights in one declared category breach exclusivity
unless one is declared non-exclusive; conflicts are named by
category with both holders, never resolved by value.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty

__all__ = ("ExclusivityBoard", "ExclusivityRight", "exclusivity_board")


class ExclusivityRight(NamedTuple):
    """One sold right with its holder and exclusivity flag."""

    exclusive_category: str
    exclusive_holder: str
    exclusive_is_exclusive: bool


class ExclusivityBoard(NamedTuple):
    """Category conflicts among sold rights."""

    exclusivity_categories: int
    exclusivity_conflicts: tuple[str, ...]
    exclusivity_verdict: str


def exclusivity_board(rights: Sequence[ExclusivityRight]) -> ExclusivityBoard:
    """Exclusive-category conflicts among declared sold rights."""
    refuse_empty(rights, "exclusivity_no_rights",
                 "no sold rights declared")
    by_category: dict[str, list[ExclusivityRight]] = {}
    for right in rights:
        by_category.setdefault(right.exclusive_category, []).append(right)
    conflicts: list[str] = []
    for category in sorted(by_category):
        holders = by_category[category]
        exclusive_holders = [right.exclusive_holder for right in holders
                             if right.exclusive_is_exclusive]
        if exclusive_holders and len(holders) > 1:
            conflicts.append(
                f"{category}: exclusive {', '.join(exclusive_holders)} "
                f"beside {len(holders) - len(exclusive_holders)} other(s)")
    verdict = "conflicts_present" if conflicts else "clean"
    return ExclusivityBoard(len(by_category), tuple(conflicts), verdict)
