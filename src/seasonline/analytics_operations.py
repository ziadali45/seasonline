"""Operational analytics: division, venue and league-wide backlog.

Split from season_analytics (team/player) so each module stays reviewable;
the aggregate helpers and basis-point convention are shared from there.
"""

from __future__ import annotations

from seasonline.repository import Repository
from seasonline.season_analytics import _aggregate, _basis_points


def division_season_summary(repo: Repository, division_id: int, *,
                            as_of: str) -> dict[str, object]:
    """Fixture completion, scoring, discipline and officiating coverage."""
    division = repo.get("division", division_id)
    fixtures = _aggregate(repo, """
        SELECT COUNT(*) AS total,
          SUM(status = 'played') AS played,
          SUM(status = 'forfeited') AS forfeited,
          SUM(status = 'postponed') AS postponed,
          SUM(status = 'cancelled') AS cancelled,
          SUM(status IN ('scheduled', 'confirmed')
              AND scheduled_on < ?) AS overdue_unplayed,
          SUM(status IN ('scheduled', 'confirmed')
              AND scheduled_on >= ?) AS remaining
        FROM fixtures WHERE division_id = ?""", (as_of, as_of, division_id))
    scoring = _aggregate(repo, """
        SELECT COUNT(r.id) AS results,
          COALESCE(SUM(r.home_score + r.away_score), 0) AS goals,
          COALESCE(SUM(r.attendance), 0) AS attendance,
          SUM(r.home_score = r.away_score) AS draws,
          SUM(r.status = 'disputed') AS disputed
        FROM results r JOIN fixtures f ON f.id = r.fixture_id
        WHERE f.division_id = ? AND r.status != 'void'""", (division_id,))
    coverage = _aggregate(repo, """
        SELECT COUNT(DISTINCT f.id) AS fixtures_with_referee,
          (SELECT COUNT(*) FROM discipline_cases c
            JOIN fixtures cf ON cf.id = c.fixture_id
            WHERE cf.division_id = ?
              AND c.status NOT IN ('dismissed')) AS discipline_cases,
          (SELECT COUNT(*) FROM teams t WHERE t.division_id = ?
             AND t.status = 'active') AS active_teams
        FROM fixtures f JOIN official_assignments a ON a.fixture_id = f.id
          AND a.assignment_role = 'referee'
          AND a.status IN ('confirmed', 'completed')
        WHERE f.division_id = ? AND f.status IN ('scheduled', 'confirmed')""",
        (division_id, division_id, division_id))
    total = int(fixtures.get("total") or 0)
    played = int(fixtures.get("played") or 0)
    results = int(scoring.get("results") or 0)
    goals = int(scoring.get("goals") or 0)
    remaining = int(fixtures.get("remaining") or 0)
    return {
        "division_id": division_id, "division": division["name"],
        "season_id": division["season_id"], "as_of": as_of,
        "fixtures_total": total, "fixtures_played": played,
        "fixtures_forfeited": int(fixtures.get("forfeited") or 0),
        "fixtures_postponed": int(fixtures.get("postponed") or 0),
        "fixtures_cancelled": int(fixtures.get("cancelled") or 0),
        "fixtures_overdue_unplayed": int(fixtures.get("overdue_unplayed") or 0),
        "fixtures_remaining": remaining,
        "completion_basis_points": _basis_points(played, total),
        "goals": goals, "draws": int(scoring.get("draws") or 0),
        "disputed_results": int(scoring.get("disputed") or 0),
        "attendance_total": int(scoring.get("attendance") or 0),
        "goals_per_result_basis_points": _basis_points(goals, results),
        "remaining_with_referee": int(coverage.get("fixtures_with_referee") or 0),
        "referee_coverage_basis_points": _basis_points(
            int(coverage.get("fixtures_with_referee") or 0), remaining),
        "discipline_cases": int(coverage.get("discipline_cases") or 0),
        "active_teams": int(coverage.get("active_teams") or 0),
    }


def venue_season_summary(repo: Repository, venue_id: int, *,
                         season_id: int) -> dict[str, object]:
    """Hosting load, pitch use and booking income for one venue-season."""
    venue = repo.get("venue", venue_id)
    repo.get("season", season_id)
    hosting = _aggregate(repo, """
        SELECT COUNT(f.id) AS fixtures,
          SUM(f.status = 'played') AS played,
          SUM(f.status = 'postponed') AS postponed,
          COUNT(DISTINCT f.pitch) AS pitches_used,
          COUNT(DISTINCT f.scheduled_on) AS match_days
        FROM fixtures f JOIN divisions d ON d.id = f.division_id
        WHERE f.venue_id = ? AND d.season_id = ?""", (venue_id, season_id))
    bookings = _aggregate(repo, """
        SELECT COUNT(*) AS bookings,
          SUM(status = 'confirmed') AS confirmed,
          SUM(status = 'completed') AS completed,
          COALESCE(SUM(CASE WHEN status IN ('confirmed', 'completed')
                            THEN cost_cents END), 0) AS booking_income_cents
        FROM venue_bookings WHERE venue_id = ?
          AND booked_on BETWEEN (SELECT starts_on FROM seasons WHERE id = ?)
                            AND (SELECT ends_on FROM seasons WHERE id = ?)""",
        (venue_id, season_id, season_id))
    fixtures = int(hosting.get("fixtures") or 0)
    match_days = int(hosting.get("match_days") or 0)
    return {
        "venue_id": venue_id, "venue": venue["name"], "season_id": season_id,
        "pitches": venue["pitches"], "fixtures": fixtures,
        "played": int(hosting.get("played") or 0),
        "postponed": int(hosting.get("postponed") or 0),
        "pitches_used": int(hosting.get("pitches_used") or 0),
        "match_days": match_days,
        "fixtures_per_match_day_basis_points": _basis_points(fixtures, match_days),
        "bookings": int(bookings.get("bookings") or 0),
        "bookings_confirmed": int(bookings.get("confirmed") or 0),
        "bookings_completed": int(bookings.get("completed") or 0),
        "booking_income_cents": int(bookings.get("booking_income_cents") or 0),
    }


def league_health(repo: Repository, *, as_of: str) -> dict[str, object]:
    """Cross-season operational backlog: money, documents, tasks, cases."""
    backlog = _aggregate(repo, """
        SELECT (SELECT COUNT(*) FROM invoices
                 WHERE status IN ('issued', 'part-paid', 'overdue')
                   AND balance_cents > 0 AND due_on < ?) AS overdue_invoices,
          (SELECT COALESCE(SUM(balance_cents), 0) FROM invoices
            WHERE status IN ('issued', 'part-paid', 'overdue')
              AND balance_cents > 0 AND due_on < ?) AS overdue_balance_cents,
          (SELECT COUNT(*) FROM documents
            WHERE status IN ('valid', 'expiring')
              AND expires_on IS NOT NULL AND expires_on < ?) AS expired_documents,
          (SELECT COUNT(*) FROM documents
            WHERE status IN ('valid', 'expiring') AND expires_on IS NOT NULL
              AND expires_on >= ? AND expires_on <= date(?, '+30 days'))
            AS documents_expiring_30d,
          (SELECT COUNT(*) FROM tasks
            WHERE status IN ('open', 'in-progress')
              AND due_on IS NOT NULL AND due_on < ?) AS overdue_tasks,
          (SELECT COUNT(*) FROM incidents
            WHERE status IN ('reported', 'investigating')) AS open_incidents,
          (SELECT COUNT(*) FROM discipline_cases
            WHERE status IN ('reported', 'charged', 'hearing'))
            AS open_discipline_cases,
          (SELECT COUNT(*) FROM registrations WHERE status = 'pending')
            AS pending_registrations,
          (SELECT COUNT(*) FROM fixtures
            WHERE status IN ('scheduled', 'confirmed')
              AND scheduled_on < ?) AS overdue_unplayed_fixtures,
          (SELECT COUNT(*) FROM audit_log) AS audit_rows,
          (SELECT COUNT(DISTINCT actor) FROM audit_log) AS audit_actors,
          (SELECT MAX(at) FROM audit_log) AS last_audit_at""",
        (as_of,) * 7)
    tallies = {key: int(backlog.get(key) or 0) for key in (
        "overdue_invoices", "overdue_balance_cents", "expired_documents",
        "documents_expiring_30d", "overdue_tasks", "open_incidents",
        "open_discipline_cases", "pending_registrations",
        "overdue_unplayed_fixtures", "audit_rows", "audit_actors")}
    backlog_items = sum(
        value for key, value in tallies.items()
        if key not in ("overdue_balance_cents", "documents_expiring_30d",
                       "audit_rows", "audit_actors"))
    return {**tallies, "as_of": as_of, "backlog_items": backlog_items,
            "last_audit_at": backlog.get("last_audit_at")}
