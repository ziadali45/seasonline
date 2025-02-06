"""One-row closeout section summaries over the composite engines.

Fees, discipline, archive and honours boards read these rows
instead of re-deriving blockers from section tuples, so the
season closeout verdict presents one consistent set of numbers.
"""

from __future__ import annotations

from collections.abc import Sequence

from seasonline.repository import Repository
from seasonline.season_closeout import (
    DisciplineFact,
    archive_closeout,
    discipline_closeout,
    fees_closeout_section,
    honours_closeout,
    season_closeout_readiness,
)


def fees_summary(*, open_balance_cents: int, overdue_cents: int,
                 draft_invoices: int, open_invoices: int,
                 total_invoices: int) -> dict[str, object]:
    """One-row fees closeout verdict in exact cents."""
    fees_verdict = fees_closeout_section(
        open_balance_cents=open_balance_cents,
        overdue_cents=overdue_cents, draft_invoices=draft_invoices,
        open_invoices=open_invoices, total_invoices=total_invoices)
    return {"open_balance_cents": fees_verdict.fees_open_balance_cents,
            "overdue_cents": fees_verdict.fees_overdue_cents,
            "draft_invoices": fees_verdict.fees_draft_invoices,
            "open_items": fees_verdict.fees_fact.section_open_items,
            "blockers": list(fees_verdict.fees_fact.section_blockers)}


def discipline_summary(cases: Sequence[DisciplineFact], *,
                       active_suspensions: int, pending_appeals: int,
                       as_of: str) -> dict[str, object]:
    """One-row discipline closeout verdict for boards."""
    discipline_verdict = discipline_closeout(
        cases, active_suspensions=active_suspensions,
        pending_appeals=pending_appeals, as_of=as_of)
    return {"open_cases": discipline_verdict.discipline_open_cases,
            "appealed_cases": discipline_verdict.discipline_appealed_cases,
            "active_suspensions":
                discipline_verdict.discipline_active_suspensions,
            "pending_appeals": discipline_verdict.discipline_pending_appeals,
            "oldest_open_days":
                discipline_verdict.discipline_oldest_open_days,
            "unpaid_fines_cents":
                discipline_verdict.discipline_unpaid_fines_cents,
            "blockers": list(
                discipline_verdict.discipline_fact.section_blockers)}


def honours_summary(*, brackets_total: int, brackets_complete: int,
                    ceremonies_held: int, awards_open: int,
                    awards_total: int) -> dict[str, object]:
    """One-row honours closeout verdict for boards."""
    honours_verdict = honours_closeout(
        brackets_total=brackets_total,
        brackets_complete=brackets_complete,
        ceremonies_held=ceremonies_held, awards_open=awards_open,
        awards_total=awards_total)
    return {"brackets": honours_verdict.honours_brackets,
            "brackets_complete": honours_verdict.honours_brackets_complete,
            "ceremonies_held": honours_verdict.honours_ceremonies_held,
            "awards_open": honours_verdict.honours_awards_open,
            "blockers": list(honours_verdict.honours_fact.section_blockers)}


def archive_summary(*, fixtures_total: int, fixtures_unsettled: int,
                    results_unverified: int,
                    registrations_pending: int) -> dict[str, object]:
    """One-row archive closeout verdict for boards."""
    archive_verdict = archive_closeout(
        fixtures_total=fixtures_total,
        fixtures_unsettled=fixtures_unsettled,
        results_unverified=results_unverified,
        registrations_pending=registrations_pending)
    return {"fixtures_total": archive_verdict.archive_fixtures_total,
            "fixtures_unsettled":
                archive_verdict.archive_fixtures_unsettled,
            "results_unverified":
                archive_verdict.archive_results_unverified,
            "registrations_pending":
                archive_verdict.archive_registrations_pending,
            "blockers": list(archive_verdict.archive_fact.section_blockers)}


def season_closeout_summary(repo: Repository, *, season_id: int,
                            as_of: str) -> dict[str, object]:
    """One-row season closeout readiness verdict for boards."""
    closeout_board = season_closeout_readiness(
        repo, season_id=season_id, as_of=as_of)
    return {"season_id": season_id, "season": closeout_board["season"],
            "as_of": as_of, "ready": closeout_board["ready"],
            "score_basis_points": closeout_board["score_basis_points"],
            "next_section": closeout_board["next_section"],
            "sections": closeout_board["sections"],
            "blockers": closeout_board["blockers"]}


def closeout_blocker_summary(repo: Repository, *, season_id: int,
                             as_of: str) -> dict[str, object]:
    """Blockers by closeout section, worst section first."""
    blocker_board = season_closeout_readiness(
        repo, season_id=season_id, as_of=as_of)
    blocker_rows = blocker_board["sections"]
    blocker_sections = (
        [row for row in blocker_rows if isinstance(row, dict)]
        if isinstance(blocker_rows, list) else [])
    blocker_open = {str(row["section"]): int(str(row["open_items"]))
                    for row in blocker_sections}
    blocker_worst = (max(blocker_open, key=lambda name: blocker_open[name])
                     if blocker_open else None)
    return {"season_id": season_id, "as_of": as_of,
            "ready": blocker_board["ready"],
            "open_by_section": blocker_open,
            "worst_section": blocker_worst,
            "next_section": blocker_board["next_section"],
            "blockers": blocker_board["blockers"]}


def closeout_score_summary(repo: Repository, *, season_id: int,
                           as_of: str) -> dict[str, object]:
    """Closeout score beside the blockers it must not hide."""
    score_board = season_closeout_readiness(
        repo, season_id=season_id, as_of=as_of)
    score_blockers = score_board["blockers"]
    return {"season_id": season_id, "as_of": as_of,
            "score_basis_points": score_board["score_basis_points"],
            "blocker_count": (len(score_blockers)
                              if isinstance(score_blockers, list) else 0),
            "ready": score_board["ready"],
            "next_section": score_board["next_section"]}


def closeout_ready_summary(repo: Repository, *, season_id: int,
                           as_of: str) -> dict[str, object]:
    """Ready or not, with the first section to clear named."""
    ready_board = season_closeout_readiness(
        repo, season_id=season_id, as_of=as_of)
    return {"season_id": season_id, "as_of": as_of,
            "ready": ready_board["ready"],
            "next_section": ready_board["next_section"],
            "score_basis_points": ready_board["score_basis_points"]}
