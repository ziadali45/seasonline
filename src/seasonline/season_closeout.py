"""Season closeout readiness: one verdict over every blocker kind.

Fees, discipline, archive and honours each have their own board;
closing a season needs them judged together, in the order an
operator clears them, with a readiness score that cannot hide a
blocker behind good marks elsewhere.  Pure composite over section
facts; the adapter gathers each section from stored rows and the
existing closeout boards, so the composite never re-derives a
number another board owns.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _close_bad
from seasonline.money import basis_points_of

CLOSEOUT_SECTIONS = ("fees", "discipline", "archive", "honours")


class SectionFact(NamedTuple):
    """One closeout section: blockers and work remaining."""

    section_name: str
    section_blockers: tuple[str, ...] = ()
    section_open_items: int = 0
    section_total_items: int = 0


class CloseoutVerdict(NamedTuple):
    """Composite closeout readiness across all sections."""

    closeout_ready: bool
    closeout_score_bp: int
    closeout_blockers: tuple[str, ...]
    closeout_sections: tuple[tuple[str, bool, int], ...]
    closeout_next_section: str | None


def closeout_composite(sections: Sequence[SectionFact]) -> CloseoutVerdict:
    """Judge season closeout from its four section facts.

    Every section must be present exactly once -- a missing
    discipline section is not a clean discipline record.  The
    score is cleared items as basis points of all items, but
    readiness needs zero blockers in every section: a season
    99% collected with one undecided appeal is not ready, and the
    verdict says so while still showing the 99%.
    ``closeout_next_section`` is the first blocked section in
    clearing order (fees, discipline, archive, honours).
    """
    closeout_names = [section.section_name for section in sections]
    _close_bad(sorted(closeout_names) != sorted(CLOSEOUT_SECTIONS),
               "closeout_sections",
               f"closeout needs sections {CLOSEOUT_SECTIONS} exactly once")
    closeout_by_name = {section.section_name: section for section in sections}
    closeout_blockers: list[str] = []
    closeout_rows: list[tuple[str, bool, int]] = []
    closeout_open_total = 0
    closeout_item_total = 0
    for closeout_name in CLOSEOUT_SECTIONS:
        closeout_section = closeout_by_name[closeout_name]
        _close_bad(closeout_section.section_open_items < 0
                   or closeout_section.section_total_items < 0
                   or closeout_section.section_open_items
                   > closeout_section.section_total_items,
                   "closeout_items",
                   f"{closeout_name} open items lie within its total")
        closeout_blockers.extend(
            f"{closeout_name}:{blocker}"
            for blocker in closeout_section.section_blockers)
        if closeout_section.section_open_items \
                and not closeout_section.section_blockers:
            closeout_blockers.append(
                f"{closeout_name}:open_items:{closeout_section.section_open_items}")
        closeout_rows.append((closeout_name,
                              not closeout_section.section_blockers
                              and not closeout_section.section_open_items,
                              closeout_section.section_open_items))
        closeout_open_total += closeout_section.section_open_items
        closeout_item_total += closeout_section.section_total_items
    closeout_next = next((name for name, clear, _open in closeout_rows
                          if not clear), None)
    return CloseoutVerdict(
        closeout_ready=not closeout_blockers,
        closeout_score_bp=basis_points_of(
            closeout_item_total - closeout_open_total, closeout_item_total)
        if closeout_item_total else (10000 if not closeout_blockers else 0),
        closeout_blockers=tuple(closeout_blockers),
        closeout_sections=tuple(closeout_rows),
        closeout_next_section=closeout_next)
