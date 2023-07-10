"""Season analytics: set-based aggregates over live operational data.

Each summary is a handful of aggregate queries (never a Python loop over
rows), with money in integer cents and rates in basis points so no float
rounding enters a board report.  Summaries refuse unknown ids rather than
returning a plausible-looking zero row for a typo.
"""

from __future__ import annotations

from seasonline.repository import Repository
from seasonline.store import Row


def _aggregate(repo: Repository, sql: str, params: tuple[object, ...]) -> Row:
    row = repo.store.query_one(sql, params)
    return row if row is not None else {}


def _basis_points(numerator: int, denominator: int) -> int:
    """Exact rate in basis points, floored; zero denominator is 0, and the
    caller also returns the raw counts so the rate is never read alone."""
    return numerator * 10000 // denominator if denominator else 0


def team_season_summary(repo: Repository, team_id: int, *,
                        season_id: int) -> dict[str, object]:
    """Playing, discipline, squad and money picture for one team-season."""
    team = repo.get("team", team_id)
    repo.get("season", season_id)
    playing = _aggregate(repo, """
        SELECT COUNT(*) AS played,
          SUM(CASE WHEN (f.home_team_id = ? AND r.home_score > r.away_score)
                    OR (f.away_team_id = ? AND r.away_score > r.home_score)
                   THEN 1 ELSE 0 END) AS won,
          SUM(r.home_score = r.away_score) AS drawn,
          SUM(CASE WHEN f.home_team_id = ? THEN r.home_score
                   ELSE r.away_score END) AS scored,
          SUM(CASE WHEN f.home_team_id = ? THEN r.away_score
                   ELSE r.home_score END) AS conceded,
          SUM(CASE WHEN (f.home_team_id = ? AND r.away_score = 0)
                    OR (f.away_team_id = ? AND r.home_score = 0)
                   THEN 1 ELSE 0 END) AS clean_sheets,
          SUM(f.home_team_id = ?) AS home_played,
          COALESCE(SUM(CASE WHEN f.home_team_id = ? THEN r.attendance END), 0)
            AS home_attendance
        FROM fixtures f JOIN divisions d ON d.id = f.division_id
        JOIN results r ON r.fixture_id = f.id AND r.status != 'void'
        WHERE d.season_id = ? AND ? IN (f.home_team_id, f.away_team_id)""",
        (team_id,) * 8 + (season_id, team_id))
    discipline = _aggregate(repo, """
        SELECT SUM(e.event_type IN ('goal', 'penalty')) AS goals_from_events,
          SUM(e.event_type = 'yellow-card') AS yellows,
          SUM(e.event_type = 'red-card') AS reds,
          (SELECT COUNT(*) FROM discipline_cases c
            WHERE c.team_id = ? AND c.status NOT IN ('dismissed')) AS cases,
          (SELECT COALESCE(SUM(fine_cents), 0) FROM discipline_cases c
            WHERE c.team_id = ? AND c.status = 'decided') AS fines_cents,
          (SELECT COALESCE(SUM(points_deducted), 0) FROM discipline_cases c
            WHERE c.team_id = ? AND c.status = 'decided') AS points_deducted
        FROM match_events e JOIN fixtures f ON f.id = e.fixture_id
        JOIN divisions d ON d.id = f.division_id
        WHERE e.team_id = ? AND d.season_id = ? AND e.status != 'void'""",
        (team_id, team_id, team_id, team_id, season_id))
    squad = _aggregate(repo, """
        SELECT SUM(status = 'approved') AS approved,
          SUM(status = 'pending') AS pending,
          SUM(status = 'approved' AND fee_waived) AS fee_waived,
          COUNT(DISTINCT shirt_number) AS shirt_numbers_used
        FROM registrations WHERE team_id = ? AND season_id = ?""",
        (team_id, season_id))
    money = _aggregate(repo, """
        SELECT COUNT(*) AS invoices,
          COALESCE(SUM(total_cents), 0) AS billed_cents,
          COALESCE(SUM(paid_cents), 0) AS paid_cents,
          COALESCE(SUM(credited_cents), 0) AS credited_cents,
          COALESCE(SUM(balance_cents), 0) AS balance_cents,
          SUM(status = 'overdue' AND balance_cents > 0) AS overdue_invoices
        FROM invoices WHERE team_id = ? AND season_id = ? AND status != 'void'""",
        (team_id, season_id))
    played = int(playing.get("played") or 0)
    won = int(playing.get("won") or 0)
    drawn = int(playing.get("drawn") or 0)
    billed = int(money.get("billed_cents") or 0)
    settled = int(money.get("paid_cents") or 0) + int(money.get("credited_cents") or 0)
    return {
        "team_id": team_id, "team": team["name"], "season_id": season_id,
        "played": played, "won": won, "drawn": drawn,
        "lost": played - won - drawn,
        "scored": int(playing.get("scored") or 0),
        "conceded": int(playing.get("conceded") or 0),
        "clean_sheets": int(playing.get("clean_sheets") or 0),
        "home_played": int(playing.get("home_played") or 0),
        "home_attendance": int(playing.get("home_attendance") or 0),
        "points_from_results": 3 * won + drawn,
        "goals_from_events": int(discipline.get("goals_from_events") or 0),
        "yellows": int(discipline.get("yellows") or 0),
        "reds": int(discipline.get("reds") or 0),
        "discipline_cases": int(discipline.get("cases") or 0),
        "fines_cents": int(discipline.get("fines_cents") or 0),
        "points_deducted": int(discipline.get("points_deducted") or 0),
        "squad_approved": int(squad.get("approved") or 0),
        "squad_pending": int(squad.get("pending") or 0),
        "squad_fee_waived": int(squad.get("fee_waived") or 0),
        "invoices": int(money.get("invoices") or 0),
        "billed_cents": billed,
        "paid_cents": int(money.get("paid_cents") or 0),
        "credited_cents": int(money.get("credited_cents") or 0),
        "balance_cents": int(money.get("balance_cents") or 0),
        "overdue_invoices": int(money.get("overdue_invoices") or 0),
        "collection_basis_points": _basis_points(settled, billed),
    }


def player_season_summary(repo: Repository, player_id: int, *,
                          season_id: int, as_of: str) -> dict[str, object]:
    """Events, discipline, clearance and money picture for one player."""
    player = repo.get("player", player_id)
    repo.get("season", season_id)
    events = _aggregate(repo, """
        SELECT SUM(e.event_type IN ('goal', 'penalty')) AS goals,
          SUM(e.event_type = 'own-goal') AS own_goals,
          SUM(e.event_type = 'yellow-card') AS yellows,
          SUM(e.event_type = 'red-card') AS reds,
          SUM(e.event_type = 'substitution') AS substitutions,
          SUM(e.event_type = 'injury') AS injuries,
          COUNT(DISTINCT e.fixture_id) AS fixtures_with_events
        FROM match_events e JOIN fixtures f ON f.id = e.fixture_id
        JOIN divisions d ON d.id = f.division_id
        WHERE e.player_id = ? AND d.season_id = ? AND e.status != 'void'""",
        (player_id, season_id))
    standing = _aggregate(repo, """
        SELECT (SELECT COUNT(*) FROM registrations
                 WHERE player_id = ? AND season_id = ?
                   AND status = 'approved') AS approved_registrations,
          (SELECT COUNT(*) FROM discipline_cases
            WHERE player_id = ? AND status NOT IN ('dismissed')) AS cases,
          (SELECT COUNT(*) FROM suspensions
            WHERE player_id = ? AND status = 'active'
              AND starts_on <= ? AND (ends_on IS NULL OR ends_on >= ?))
            AS active_suspensions,
          (SELECT COALESCE(SUM(matches_banned - matches_served), 0)
             FROM suspensions WHERE player_id = ? AND status = 'active')
            AS ban_matches_remaining,
          (SELECT MAX(expires_on) FROM medical_clearances
            WHERE player_id = ? AND status = 'valid') AS clearance_expires_on""",
        (player_id, season_id, player_id, player_id, as_of, as_of,
         player_id, player_id))
    money = _aggregate(repo, """
        SELECT COALESCE(SUM(total_cents), 0) AS billed_cents,
          COALESCE(SUM(paid_cents), 0) AS paid_cents,
          COALESCE(SUM(balance_cents), 0) AS balance_cents
        FROM invoices WHERE player_id = ? AND season_id = ?
          AND status != 'void'""", (player_id, season_id))
    clearance_expires = standing.get("clearance_expires_on")
    return {
        "player_id": player_id, "player": player["full_name"],
        "season_id": season_id, "as_of": as_of,
        "goals": int(events.get("goals") or 0),
        "own_goals": int(events.get("own_goals") or 0),
        "yellows": int(events.get("yellows") or 0),
        "reds": int(events.get("reds") or 0),
        "substitutions": int(events.get("substitutions") or 0),
        "injuries": int(events.get("injuries") or 0),
        "fixtures_with_events": int(events.get("fixtures_with_events") or 0),
        "approved_registrations": int(standing.get("approved_registrations") or 0),
        "discipline_cases": int(standing.get("cases") or 0),
        "active_suspensions": int(standing.get("active_suspensions") or 0),
        "ban_matches_remaining": int(standing.get("ban_matches_remaining") or 0),
        "clearance_expires_on": clearance_expires,
        "clearance_current": bool(clearance_expires and str(clearance_expires) >= as_of),
        "billed_cents": int(money.get("billed_cents") or 0),
        "paid_cents": int(money.get("paid_cents") or 0),
        "balance_cents": int(money.get("balance_cents") or 0),
    }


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
              AND scheduled_on < ?) AS overdue_unplayed_fixtures""",
        (as_of,) * 8)
    tallies = {key: int(backlog.get(key) or 0) for key in (
        "overdue_invoices", "overdue_balance_cents", "expired_documents",
        "documents_expiring_30d", "overdue_tasks", "open_incidents",
        "open_discipline_cases", "pending_registrations",
        "overdue_unplayed_fixtures")}
    backlog_items = sum(
        value for key, value in tallies.items()
        if key not in ("overdue_balance_cents", "documents_expiring_30d"))
    return {**tallies, "as_of": as_of, "backlog_items": backlog_items}
