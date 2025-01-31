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
from seasonline.repository import Repository
from seasonline.timeutil import parse_date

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
    _close_bad(sorted(closeout_names) != sorted(CLOSEOUT_SECTIONS), "closeout_sections",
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
                   > closeout_section.section_total_items, "closeout_items",
                   f"{closeout_name} open items lie within its total")
        closeout_blockers.extend( f"{closeout_name}:{blocker}"
            for blocker in closeout_section.section_blockers)
        if closeout_section.section_open_items \
                and not closeout_section.section_blockers:
            closeout_blockers.append(
                f"{closeout_name}:open_items:{closeout_section.section_open_items}")
        closeout_rows.append((closeout_name, not closeout_section.section_blockers
                              and not closeout_section.section_open_items,
                              closeout_section.section_open_items))
        closeout_open_total += closeout_section.section_open_items
        closeout_item_total += closeout_section.section_total_items
    closeout_next = next((name for name, clear, _open in closeout_rows
                          if not clear), None)
    return CloseoutVerdict( closeout_ready=not closeout_blockers,
        closeout_score_bp=basis_points_of(
            closeout_item_total - closeout_open_total, closeout_item_total)
        if closeout_item_total else (10000 if not closeout_blockers else 0),
        closeout_blockers=tuple(closeout_blockers), closeout_sections=tuple(closeout_rows),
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
    return DisciplineSection( discipline_open_cases=len(discipline_open),
        discipline_appealed_cases=sum( 1 for case in cases if case.discipline_status == "appealed"),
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
    _close_bad(min(brackets_total, brackets_complete, ceremonies_held,
                   awards_open, awards_total) < 0,
               "honours_counts", "honours counts must not be negative")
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
    return HonoursSection( honours_brackets=brackets_total,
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
    _close_bad(min(fixtures_total, fixtures_unsettled, results_unverified,
                   registrations_pending) < 0,
               "archive_counts", "archive counts must not be negative")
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


def season_closeout_readiness(repo: Repository, *, season_id: int, as_of: str) -> dict[str, object]:
    """Composite closeout readiness for one season, all sections.

    Fees blockers come from the fees closeout board itself, so the
    composite can never disagree with it; discipline, archive and
    honours counts are read in season scope and judged by their
    pure sections.  One verdict: ready only with zero blockers,
    score showing progress, next section naming where to start.
    """
    from seasonline.fees_closeout import season_fees_closeout

    closeout_season = repo.get("season", season_id)
    parse_date(as_of, field="as_of")
    closeout_fees = season_fees_closeout(repo, season_id=season_id, as_of=as_of)
    closeout_fees_blockers = closeout_fees["blockers"]
    closeout_fees_list = (list(closeout_fees_blockers)
                          if isinstance(closeout_fees_blockers, list) else [])
    closeout_fees_fact = SectionFact(
        section_name="fees",
        section_blockers=tuple(str(blocker) for blocker in closeout_fees_list),
        section_open_items=len(closeout_fees_list),
        section_total_items=max(len(closeout_fees_list), 1))
    closeout_case_rows = repo.store.query(
        "SELECT c.status, c.reported_on, c.fine_cents FROM discipline_cases c"
        " LEFT JOIN fixtures f ON f.id = c.fixture_id"
        " LEFT JOIN divisions fd ON fd.id = f.division_id" " LEFT JOIN teams t ON t.id = c.team_id"
        " LEFT JOIN divisions td ON td.id = t.division_id"
        " WHERE fd.season_id = ? OR td.season_id = ?", (season_id, season_id))
    closeout_suspensions = repo.store.scalar_int(
        "SELECT COUNT(*) FROM suspensions s" " JOIN discipline_cases c ON c.id = s.case_id"
        " LEFT JOIN fixtures f ON f.id = c.fixture_id"
        " LEFT JOIN divisions fd ON fd.id = f.division_id" " LEFT JOIN teams t ON t.id = c.team_id"
        " LEFT JOIN divisions td ON td.id = t.division_id" " WHERE s.status = 'active'"
        " AND (fd.season_id = ? OR td.season_id = ?)", (season_id, season_id))
    closeout_appeals = repo.store.scalar_int(
        "SELECT COUNT(*) FROM appeals a" " JOIN discipline_cases c ON c.id = a.case_id"
        " LEFT JOIN fixtures f ON f.id = c.fixture_id"
        " LEFT JOIN divisions fd ON fd.id = f.division_id" " LEFT JOIN teams t ON t.id = c.team_id"
        " LEFT JOIN divisions td ON td.id = t.division_id"
        " WHERE a.status IN ('lodged', 'hearing')" " AND (fd.season_id = ? OR td.season_id = ?)",
        (season_id, season_id))
    closeout_discipline = discipline_closeout(tuple(
        DisciplineFact(discipline_status=str(case_row["status"]),
                       discipline_reported_on=str(case_row["reported_on"]),
                       discipline_fine_cents=int(str(case_row["fine_cents"])))
        for case_row in closeout_case_rows),
        active_suspensions=closeout_suspensions,
        pending_appeals=closeout_appeals, as_of=as_of)
    closeout_counts = repo.store.query_one(
        "SELECT" " (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        "   ON d.id = f.division_id WHERE d.season_id = ?) AS fixtures_total,"
        " (SELECT COUNT(*) FROM fixtures f JOIN divisions d"
        "   ON d.id = f.division_id WHERE d.season_id = ?"
        "   AND f.status IN ('scheduled', 'confirmed', 'postponed'))"
        "   AS fixtures_unsettled,"
        " (SELECT COUNT(*) FROM results r JOIN fixtures f"
        "   ON f.id = r.fixture_id JOIN divisions d ON d.id = f.division_id"
        "   WHERE d.season_id = ? AND r.status IN ('recorded', 'disputed'))"
        "   AS results_unverified," " (SELECT COUNT(*) FROM registrations WHERE season_id = ?"
        "   AND status = 'pending') AS registrations_pending,"
        " (SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
        "   ON d.id = b.division_id WHERE d.season_id = ?) AS brackets_total,"
        " (SELECT COUNT(*) FROM playoff_brackets b JOIN divisions d"
        "   ON d.id = b.division_id WHERE d.season_id = ?"
        "   AND b.status = 'complete') AS brackets_complete,"
        " (SELECT COUNT(*) FROM honours_ceremonies"
        "   WHERE season_id = ? AND status = 'held') AS ceremonies_held,"
        " (SELECT COUNT(*) FROM awards WHERE season_id = ?"
        "   AND status IN ('nominated', 'shortlisted')) AS awards_open,"
        " (SELECT COUNT(*) FROM awards WHERE season_id = ?) AS awards_total",
        (season_id,) * 9) or {}
    def _count(key: str) -> int:
        return int(str(closeout_counts.get(key) or 0))

    closeout_archive = archive_closeout(
        fixtures_total=_count("fixtures_total"),
        fixtures_unsettled=_count("fixtures_unsettled"),
        results_unverified=_count("results_unverified"),
        registrations_pending=_count("registrations_pending"))
    closeout_honours = honours_closeout(
        brackets_total=_count("brackets_total"),
        brackets_complete=_count("brackets_complete"),
        ceremonies_held=_count("ceremonies_held"),
        awards_open=_count("awards_open"), awards_total=_count("awards_total"))
    closeout_verdict = closeout_composite((
        closeout_fees_fact, closeout_discipline.discipline_fact,
        closeout_archive.archive_fact, closeout_honours.honours_fact))
    return {"season_id": season_id, "season": closeout_season["name"],
            "as_of": as_of, "ready": closeout_verdict.closeout_ready,
            "score_basis_points": closeout_verdict.closeout_score_bp,
            "blockers": list(closeout_verdict.closeout_blockers),
            "next_section": closeout_verdict.closeout_next_section,
            "sections": [{"section": name, "clear": clear, "open_items": open_items}
                         for name, clear, open_items
                         in closeout_verdict.closeout_sections],
            "fees": {"blockers": closeout_fees["blockers"],
                     "open_balance_cents": closeout_fees["open_balance_cents"]},
            "discipline": {
                "open_cases": closeout_discipline.discipline_open_cases,
                "active_suspensions":
                    closeout_discipline.discipline_active_suspensions,
                "pending_appeals": closeout_discipline.discipline_pending_appeals,
                "oldest_open_days":
                    closeout_discipline.discipline_oldest_open_days},
            "archive": {"fixtures_total": closeout_archive.archive_fixtures_total,
                        "fixtures_unsettled":
                            closeout_archive.archive_fixtures_unsettled,
                        "results_unverified":
                            closeout_archive.archive_results_unverified,
                        "registrations_pending":
                            closeout_archive.archive_registrations_pending},
            "honours": {"brackets": closeout_honours.honours_brackets,
                        "brackets_complete":
                            closeout_honours.honours_brackets_complete,
                        "ceremonies_held": closeout_honours.honours_ceremonies_held,
                        "awards_open": closeout_honours.honours_awards_open}}


class CloseoutTrend(NamedTuple):
    """Movement between two closeout readings."""

    trend_score_delta_bp: int
    trend_blockers_cleared: tuple[str, ...]
    trend_blockers_new: tuple[str, ...]
    trend_sections_cleared: tuple[str, ...]
    trend_direction: str


def closeout_trend(before: CloseoutVerdict,
                   after: CloseoutVerdict) -> CloseoutTrend:
    """Compare two closeout verdicts: what cleared, what appeared.

    Direction is ``ready`` when the later verdict is ready,
    ``improving`` when blockers fell without new ones, ``mixed``
    when some cleared and others appeared, ``stalled`` when the
    blocker set is unchanged, and ``regressing`` when new
    blockers outnumber cleared ones.  Score delta alone never
    decides direction -- a higher score with a new blocker is
    mixed, not improving.
    """
    trend_before = set(before.closeout_blockers)
    trend_after = set(after.closeout_blockers)
    trend_cleared = tuple(sorted(trend_before - trend_after))
    trend_new = tuple(sorted(trend_after - trend_before))
    trend_sections_cleared = tuple(
        name for (name, clear_before, _open_before), (_name, clear_after, _open_after)
        in zip(before.closeout_sections, after.closeout_sections, strict=True)
        if clear_after and not clear_before)
    if after.closeout_ready:
        trend_direction = "ready"
    elif trend_cleared and not trend_new:
        trend_direction = "improving"
    elif trend_cleared and trend_new:
        trend_direction = "mixed"
    elif trend_new:
        trend_direction = "regressing"
    else:
        trend_direction = "stalled"
    return CloseoutTrend(
        trend_score_delta_bp=after.closeout_score_bp - before.closeout_score_bp,
        trend_blockers_cleared=trend_cleared, trend_blockers_new=trend_new,
        trend_sections_cleared=trend_sections_cleared,
        trend_direction=trend_direction)


class FeesSection(NamedTuple):
    """Fees closeout detail: balance, ageing and draft invoices."""

    fees_open_balance_cents: int
    fees_overdue_cents: int
    fees_draft_invoices: int
    fees_fact: SectionFact


def fees_closeout_section(*, open_balance_cents: int, overdue_cents: int,
                          draft_invoices: int, open_invoices: int,
                          total_invoices: int) -> FeesSection:
    """Judge the fees section from exact cent figures.

    Overdue money blocks separately from merely open money: an
    invoice not yet due is a receivable, an overdue one is a
    debt.  Draft invoices block because unbilled fees cannot be
    collected after archive.  All figures are exact cents, never
    rounded to a presentable number.
    """
    _close_bad(min(open_balance_cents, overdue_cents, draft_invoices,
                   open_invoices, total_invoices) < 0,
               "fees_counts", "fees figures must not be negative")
    _close_bad(overdue_cents > open_balance_cents
               or open_invoices > total_invoices,
               "fees_counts_order",
               "fees part figures lie within their totals")
    fees_blockers = tuple(blocker for blocker in (
        f"unsettled_fees_cents:{open_balance_cents}"
        if open_balance_cents else "",
        f"overdue_fees_cents:{overdue_cents}" if overdue_cents else "",
        f"draft_invoices:{draft_invoices}" if draft_invoices else "")
        if blocker)
    return FeesSection(
        fees_open_balance_cents=open_balance_cents,
        fees_overdue_cents=overdue_cents,
        fees_draft_invoices=draft_invoices,
        fees_fact=SectionFact(
            section_name="fees", section_blockers=fees_blockers,
            section_open_items=open_invoices + draft_invoices,
            section_total_items=max(total_invoices, open_invoices
                                    + draft_invoices)))


def closeout_trend_summary(before: CloseoutVerdict,
                           after: CloseoutVerdict) -> dict[str, object]:
    """One-row closeout trend for boards and reports."""
    trend_verdict = closeout_trend(before, after)
    return {"direction": trend_verdict.trend_direction,
            "score_delta_basis_points": trend_verdict.trend_score_delta_bp,
            "blockers_before": len(before.closeout_blockers),
            "blockers_after": len(after.closeout_blockers),
            "blockers_cleared": list(trend_verdict.trend_blockers_cleared),
            "blockers_new": list(trend_verdict.trend_blockers_new),
            "sections_cleared": list(trend_verdict.trend_sections_cleared),
            "ready": after.closeout_ready}


def closeout_section_summary(section: SectionFact) -> dict[str, object]:
    """One-row closeout section verdict for boards."""
    from seasonline.money import basis_points_of

    section_open = section.section_open_items
    return {"section": section.section_name,
            "open_items": section_open,
            "total_items": section.section_total_items,
            "clear_basis_points": basis_points_of(
                section.section_total_items - section_open,
                section.section_total_items),
            "blockers": list(section.section_blockers),
            "clear": not section.section_blockers and section_open == 0}


def closeout_composite_summary(
        sections: Sequence[SectionFact]) -> dict[str, object]:
    """One-row season closeout readiness verdict for boards."""
    composite_verdict = closeout_composite(sections)
    return {"ready": composite_verdict.closeout_ready,
            "score_basis_points": composite_verdict.closeout_score_bp,
            "next_section": composite_verdict.closeout_next_section,
            "blockers": list(composite_verdict.closeout_blockers),
            "sections": [{"section": name, "clear": clear,
                          "open_items": open_items}
                         for name, clear, open_items
                         in composite_verdict.closeout_sections]}
