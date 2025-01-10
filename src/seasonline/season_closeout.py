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


class DisciplineFact(NamedTuple):
    """One discipline case for closeout: status and report date."""

    discipline_status: str
    discipline_reported_on: str
    discipline_fine_cents: int = 0


class DisciplineSection(NamedTuple):
    """Discipline closeout position for one season."""

    discipline_open_cases: int
    discipline_appealed_cases: int
    discipline_active_suspensions: int
    discipline_pending_appeals: int
    discipline_oldest_open_days: int | None
    discipline_unpaid_fines_cents: int
    discipline_fact: SectionFact


def discipline_closeout(cases: Sequence[DisciplineFact], *,
                        active_suspensions: int,
                        pending_appeals: int,
                        as_of: str) -> DisciplineSection:
    """Judge discipline readiness to close a season.

    Open cases (reported, charged, hearing, appealed) block;
    decided and dismissed cases are history.  An active suspension
    blocks only when it belongs to this season's cases -- the
    adapter scopes it -- because a ban carrying into next season
    must be recorded as carried, not silently dropped at archive.
    Unpaid fines on decided cases block in exact cents.
    """
    from seasonline.timeutil import parse_date

    discipline_day = parse_date(as_of, field="as_of")
    _close_bad(active_suspensions < 0 or pending_appeals < 0,
               "discipline_counts", "discipline counts must not be negative")
    discipline_open = [case for case in cases
                       if case.discipline_status in
                       ("reported", "charged", "hearing", "appealed")]
    discipline_ages = [(discipline_day
                        - parse_date(case.discipline_reported_on,
                                     field="reported_on")).days
                       for case in discipline_open]
    _close_bad(any(age < 0 for age in discipline_ages),
               "discipline_reported_future",
               "an open case cannot be reported after the reading date")
    discipline_fines = sum(case.discipline_fine_cents for case in cases
                           if case.discipline_status == "decided")
    _close_bad(any(case.discipline_fine_cents < 0 for case in cases),
               "discipline_fine", "case fines must not be negative")
    discipline_blockers = tuple(blocker for blocker in (
        f"open_discipline_cases:{len(discipline_open)}"
        if discipline_open else "",
        f"active_suspensions:{active_suspensions}"
        if active_suspensions else "",
        f"pending_appeals:{pending_appeals}" if pending_appeals else "",
        f"unpaid_fines_cents:{discipline_fines}"
        if discipline_fines else "") if blocker)
    return DisciplineSection(
        discipline_open_cases=len(discipline_open),
        discipline_appealed_cases=sum(
            1 for case in cases if case.discipline_status == "appealed"),
        discipline_active_suspensions=active_suspensions,
        discipline_pending_appeals=pending_appeals,
        discipline_oldest_open_days=(max(discipline_ages)
                                     if discipline_ages else None),
        discipline_unpaid_fines_cents=discipline_fines,
        discipline_fact=SectionFact(
            section_name="discipline", section_blockers=discipline_blockers,
            section_open_items=(len(discipline_open) + active_suspensions
                                + pending_appeals),
            section_total_items=(len(cases) + active_suspensions
                                 + pending_appeals)))


class HonoursSection(NamedTuple):
    """Honours closeout position: brackets, ceremonies, awards."""

    honours_brackets: int
    honours_brackets_complete: int
    honours_ceremonies_held: int
    honours_awards_open: int
    honours_fact: SectionFact


def honours_closeout(*, brackets_total: int, brackets_complete: int,
                     ceremonies_held: int, awards_open: int,
                     awards_total: int) -> HonoursSection:
    """Judge honours readiness to close a season.

    Every bracket must be complete and its ceremony held -- a
    champion without a ceremony is an honours debt, not a detail.
    Open awards (nominated or shortlisted) block: archiving with
    an undecided award loses the decision.  A season with no
    brackets and no awards is clean, not blocked.
    """
    _close_bad(min(brackets_total, brackets_complete, ceremonies_held,
                   awards_open, awards_total) < 0,
               "honours_counts", "honours counts must not be negative")
    _close_bad(brackets_complete > brackets_total
               or ceremonies_held > brackets_total
               or awards_open > awards_total,
               "honours_counts_order",
               "honours part counts lie within their totals")
    honours_blockers = tuple(blocker for blocker in (
        f"brackets_incomplete:{brackets_total - brackets_complete}"
        if brackets_complete < brackets_total else "",
        f"ceremonies_not_held:{brackets_complete - ceremonies_held}"
        if ceremonies_held < brackets_complete else "",
        f"awards_open:{awards_open}" if awards_open else "") if blocker)
    return HonoursSection(
        honours_brackets=brackets_total,
        honours_brackets_complete=brackets_complete,
        honours_ceremonies_held=ceremonies_held,
        honours_awards_open=awards_open,
        honours_fact=SectionFact(
            section_name="honours", section_blockers=honours_blockers,
            section_open_items=((brackets_total - brackets_complete)
                                + (brackets_complete - ceremonies_held)
                                + awards_open),
            section_total_items=brackets_total + brackets_complete
            + awards_total))
