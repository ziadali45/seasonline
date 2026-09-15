"""Closeout sections: discipline, honours and archive judged alone.

Split from the season closeout composite: each section board
answers whether its own corner is clear -- open discipline cases,
unfinished honours brackets, unsettled fixtures -- before the
composite weighs them together, so a section verdict can be read
without the readiness score hiding it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _close_bad
from seasonline.errors import refuse_negative
from seasonline.timeutil import parse_date


class SectionFact(NamedTuple):
    """One closeout section: blockers and work remaining."""

    section_name: str
    section_blockers: tuple[str, ...] = ()
    section_open_items: int = 0
    section_total_items: int = 0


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
                        active_suspensions: int, pending_appeals: int,
                        as_of: str) -> DisciplineSection:
    """Judge discipline readiness to close a season.

    Open cases (reported, charged, hearing, appealed) block;
    decided and dismissed cases are history.  An active suspension
    blocks only when it belongs to this season's cases -- the
    adapter scopes it -- because a ban carrying into next season
    must be recorded as carried, not silently dropped at archive.
    Unpaid fines on decided cases block in exact cents.
    """
    discipline_day = parse_date(as_of, field="as_of")
    _close_bad(active_suspensions < 0 or pending_appeals < 0,
               "discipline_counts", "discipline counts must not be negative")
    discipline_open = [case for case in cases
                       if case.discipline_status in
                       ("reported", "charged", "hearing", "appealed")]
    discipline_ages = [(discipline_day
                        - parse_date(case.discipline_reported_on, field="reported_on")).days
                       for case in discipline_open]
    _close_bad(any(age < 0 for age in discipline_ages), "discipline_reported_future",
               "an open case cannot be reported after the reading date")
    discipline_fines = sum(case.discipline_fine_cents for case in cases
                           if case.discipline_status == "decided")
    _close_bad(any(case.discipline_fine_cents < 0 for case in cases),
               "discipline_fine", "case fines must not be negative")
    discipline_blockers = tuple(blocker for blocker in (
        f"open_discipline_cases:{len(discipline_open)}"
        if discipline_open else "", f"active_suspensions:{active_suspensions}"
        if active_suspensions else "",
        f"pending_appeals:{pending_appeals}" if pending_appeals else "",
        f"unpaid_fines_cents:{discipline_fines}"
        if discipline_fines else "") if blocker)
    return DisciplineSection(discipline_open_cases=len(discipline_open),
        discipline_appealed_cases=sum(1 for case in cases if case.discipline_status == "appealed"),
        discipline_active_suspensions=active_suspensions,
        discipline_pending_appeals=pending_appeals,
        discipline_oldest_open_days=(max(discipline_ages)
                                     if discipline_ages else None),
        discipline_unpaid_fines_cents=discipline_fines, discipline_fact=SectionFact(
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
                     ceremonies_held: int, awards_open: int, awards_total: int) -> HonoursSection:
    """Judge honours readiness to close a season.

    Every bracket must be complete and its ceremony held -- a
    champion without a ceremony is an honours debt, not a detail.
    Open awards (nominated or shortlisted) block: archiving with
    an undecided award loses the decision.  A season with no
    brackets and no awards is clean, not blocked.
    """
    refuse_negative("honours_counts", "honours", brackets_total,
                    brackets_complete, ceremonies_held, awards_open,
                    awards_total)
    _close_bad(brackets_complete > brackets_total
               or ceremonies_held > brackets_total
               or awards_open > awards_total, "honours_counts_order",
               "honours part counts lie within their totals")
    honours_blockers = tuple(blocker for blocker in (
        f"brackets_incomplete:{brackets_total - brackets_complete}"
        if brackets_complete < brackets_total else "",
        f"ceremonies_not_held:{brackets_complete - ceremonies_held}"
        if ceremonies_held < brackets_complete else "",
        f"awards_open:{awards_open}" if awards_open else "") if blocker)
    return HonoursSection(honours_brackets=brackets_total,
        honours_brackets_complete=brackets_complete, honours_ceremonies_held=ceremonies_held,
        honours_awards_open=awards_open, honours_fact=SectionFact(
            section_name="honours", section_blockers=honours_blockers,
            section_open_items=((brackets_total - brackets_complete)
                                + (brackets_complete - ceremonies_held)
                                + awards_open),
            section_total_items=brackets_total + brackets_complete
            + awards_total))


class ArchiveSection(NamedTuple):
    """Archive closeout position: fixtures, results, registrations."""

    archive_fixtures_total: int
    archive_fixtures_unsettled: int
    archive_results_unverified: int
    archive_registrations_pending: int
    archive_fact: SectionFact


def archive_closeout(*, fixtures_total: int, fixtures_unsettled: int,
                     results_unverified: int, registrations_pending: int) -> ArchiveSection:
    """Judge archive readiness: nothing live may be frozen mid-state.

    Unsettled fixtures (scheduled, confirmed, postponed) block --
    archiving would freeze a match that never happened as if it
    had.  Unverified results block because the table they feed is
    not final.  Pending registrations block because a decision
    owed to a player must not vanish into an archive.
    """
    refuse_negative("archive_counts", "archive", fixtures_total,
                    fixtures_unsettled, results_unverified,
                    registrations_pending)
    _close_bad(fixtures_unsettled > fixtures_total, "archive_counts_order",
               "unsettled fixtures lie within the fixture total")
    archive_blockers = tuple(blocker for blocker in (
        f"fixtures_unsettled:{fixtures_unsettled}"
        if fixtures_unsettled else "",
        f"results_unverified:{results_unverified}"
        if results_unverified else "",
        f"registrations_pending:{registrations_pending}"
        if registrations_pending else "") if blocker)
    return ArchiveSection(
        archive_fixtures_total=fixtures_total,
        archive_fixtures_unsettled=fixtures_unsettled,
        archive_results_unverified=results_unverified,
        archive_registrations_pending=registrations_pending,
        archive_fact=SectionFact(
            section_name="archive", section_blockers=archive_blockers,
            section_open_items=(fixtures_unsettled + results_unverified
                                + registrations_pending),
            section_total_items=fixtures_total + results_unverified
            + registrations_pending))


