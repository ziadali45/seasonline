"""Integrity checks: drift the domain rules should have prevented.

Each check is one set-based query returning a violation count.  Checks are
data rows behind one runner, not hand-written functions per check, so adding
a check is adding a row.  A non-zero count is reported, never auto-repaired
silently -- repair is an operator decision with an audit trail.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.repository import Repository
from seasonline.sql_shapes import (
    EVENT_FIXTURE_JOIN,
    FIXTURE_TEAMS_JOIN,
    REGISTRATION_COUNT,
    REGISTRATION_PLAYER_LEFT_JOIN,
    REGISTRATION_TEAM_LEFT_JOIN,
    RESULT_FIXTURE_JOIN,
    TEAM_DIVISION_JOIN,
    upcoming_fixture_clause,
)


class Check(NamedTuple):
    name: str  # check name
    description: str
    sql: str


CHECKS: tuple[Check, ...] = (
    Check("orphan-registrations", "registrations naming a missing player or team",
          REGISTRATION_COUNT + REGISTRATION_PLAYER_LEFT_JOIN
          + REGISTRATION_TEAM_LEFT_JOIN +
          " WHERE p.id IS NULL OR t.id IS NULL"),
    Check("double-registration", "players approved with two teams in one season",
          "SELECT COUNT(*) FROM (SELECT player_id, season_id FROM registrations"
          " WHERE status = 'approved' GROUP BY player_id, season_id"
          " HAVING COUNT(DISTINCT team_id) > 1)"),
    Check("roster-over-max", "teams approved beyond the division roster maximum",
          "SELECT COUNT(*) FROM (SELECT t.id FROM teams t" + TEAM_DIVISION_JOIN +
          " JOIN registrations r ON r.team_id = t.id AND r.status = 'approved'"
          " GROUP BY t.id, d.roster_max HAVING COUNT(*) > d.roster_max)"),
    Check("fixture-self-play", "fixtures where home and away team match",
          "SELECT COUNT(*) FROM fixtures WHERE home_team_id = away_team_id"),
    Check("fixture-cross-division", "fixtures naming teams outside the division",
          "SELECT COUNT(*) FROM fixtures f" + FIXTURE_TEAMS_JOIN +
          " WHERE h.division_id != f.division_id OR a.division_id != f.division_id"),
    Check("played-without-result", "played fixtures with no live result",
          "SELECT COUNT(*) FROM fixtures f WHERE f.status = 'played' AND NOT EXISTS"
          " (SELECT 1 FROM results r WHERE r.fixture_id = f.id AND r.status != 'void')"),
    Check("result-without-played", "live results on fixtures not played/forfeited",
          "SELECT COUNT(*) FROM results r" + RESULT_FIXTURE_JOIN +
          " WHERE r.status != 'void' AND f.status NOT IN ('played','forfeited')"),
    Check("score-drift", "fixture derived scores disagreeing with the result",
          "SELECT COUNT(*) FROM fixtures f JOIN results r ON r.fixture_id = f.id"
          " WHERE r.status != 'void' AND (f.home_score IS NOT r.home_score"
          " OR f.away_score IS NOT r.away_score)"),
    Check("invoice-balance-drift", "invoice balance not total minus paid minus credited",
          "SELECT COUNT(*) FROM invoices WHERE status NOT IN ('draft','void')"
          " AND balance_cents IS NOT (total_cents - paid_cents - credited_cents)"),
    Check("invoice-total-drift", "invoice total disagreeing with active lines",
          "SELECT COUNT(*) FROM invoices i WHERE i.total_cents IS NOT"
          " (SELECT COALESCE(SUM(amount_cents),0) FROM invoice_lines l"
          "  WHERE l.invoice_id = i.id AND l.status = 'active')"),
    Check("over-allocated-payment", "payments allocated beyond their amount",
          "SELECT COUNT(*) FROM payments p WHERE p.amount_cents <"
          " (SELECT COALESCE(SUM(amount_cents),0) FROM allocations a"
          "  WHERE a.payment_id = p.id AND a.status = 'active')"),
    Check("allocation-to-void", "active allocations against void invoices",
          "SELECT COUNT(*) FROM allocations a JOIN invoices i ON i.id = a.invoice_id"
          " WHERE a.status = 'active' AND i.status = 'void'"),
    Check("suspension-without-case", "active suspensions with no discipline case",
          "SELECT COUNT(*) FROM suspensions"
          " WHERE status = 'active' AND case_id IS NULL"),
    Check("banned-player-event", "match events by players under active suspension",
          "SELECT COUNT(*) FROM match_events e" + EVENT_FIXTURE_JOIN +
          " JOIN suspensions s ON s.player_id = e.player_id AND s.status = 'active'"
          " WHERE e.player_id IS NOT NULL AND f.scheduled_on >= s.starts_on"
          " AND (s.ends_on IS NULL OR f.scheduled_on <= s.ends_on)"),
    Check("official-double-booked", "officials covering overlapping fixtures",
          "SELECT COUNT(*) FROM official_assignments a"
          " JOIN official_assignments b ON b.official_id = a.official_id AND b.id > a.id"
          " JOIN fixtures fa ON fa.id = a.fixture_id"
          " JOIN fixtures fb ON fb.id = b.fixture_id"
          " WHERE a.status IN ('offered','confirmed') AND b.status IN ('offered','confirmed')"
          " AND fa.scheduled_on = fb.scheduled_on AND fa.kickoff_at = fb.kickoff_at"),
    Check("venue-double-booked", "venue pitches with two live fixtures at once",
          "SELECT COUNT(*) FROM fixtures a JOIN fixtures b"
          " ON b.venue_id = a.venue_id AND b.pitch = a.pitch AND b.id > a.id"
          " WHERE a.venue_id IS NOT NULL AND a.scheduled_on = b.scheduled_on"
          " AND a.kickoff_at = b.kickoff_at"
          " AND " + upcoming_fixture_clause("a") +
          " AND " + upcoming_fixture_clause("b")),
    Check("expired-clearance-approved", "approved players whose clearance has expired",
          REGISTRATION_COUNT +
          " JOIN medical_clearances m ON m.player_id = r.player_id"
          " WHERE r.status = 'approved' AND m.status = 'valid'"
          " AND m.expires_on < r.registered_on"),
    Check("bracket-winner-not-playing", "bracket winners who were not in the slot",
          "SELECT COUNT(*) FROM bracket_slots WHERE winner_team_id IS NOT NULL"
          " AND winner_team_id NOT IN (home_team_id, away_team_id)"),
    Check("negative-derived", "negative derived totals that should never occur",
          "SELECT (SELECT COUNT(*) FROM invoices WHERE balance_cents < 0)"
          " + (SELECT COUNT(*) FROM payments WHERE unallocated_cents < 0)"),
    Check("audit-actor-blank", "audit rows with a blank actor",
          "SELECT COUNT(*) FROM audit_log WHERE TRIM(actor) = ''"),
)


def run_checks(repo: Repository) -> list[dict[str, object]]:
    """Run every check set-based; one row per check with its count."""
    run_parts = [
        (f"SELECT '{run_check.name}' AS name, ({run_check.sql}) AS violations", ())
        for run_check in CHECKS
    ]
    run_counts = {str(run_row["name"]): int(run_row["violations"] or 0)
              for run_row in repo.store.union_rows(run_parts)}
    return [
        {"check": run_check.name, "description": run_check.description,
         "violations": run_counts.get(run_check.name, 0)}
        for run_check in CHECKS
    ]


def _violations(row: dict[str, object]) -> int:
    violations_value = row["violations"]
    return violations_value if isinstance(violations_value, int) else 0


def check_summary(repo: Repository) -> dict[str, object]:
    check_rows = run_checks(repo)
    check_failing = [check_row for check_row in check_rows if _violations(check_row) > 0]
    return {"checks": len(check_rows),
        "failing": len(check_failing),
        "violations": sum(_violations(check_row) for check_row in check_rows),
        "failing_checks": [check_row["check"] for check_row in check_failing],}
