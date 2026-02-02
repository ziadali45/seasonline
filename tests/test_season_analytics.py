"""Season analytics against the deterministic demo seed, then enriched."""

from __future__ import annotations

from seasonline.errors import RefusalError
from seasonline.repository import Repository
from seasonline.season_analytics import player_season_summary, team_season_summary
from tests.factories import (
    AT,
    record_clearance,
    record_event,
    record_payment,
    refusal_batch,
)


def test_team_summary_seeded_leader(repo: Repository, demo: dict) -> None:
    team_summary = team_season_summary(repo, 2, season_id=1)
    assert team_summary["team"] == "Eastvale Rovers"
    assert (team_summary["played"], team_summary["won"], team_summary["drawn"],
            team_summary["lost"]) == (1, 1, 0, 0)
    assert (team_summary["scored"], team_summary["conceded"],
            team_summary["points_from_results"]) == (2, 1, 3)
    assert (team_summary["home_played"], team_summary["home_attendance"]) == (1, 250)
    assert (team_summary["squad_approved"], team_summary["squad_pending"]) == (6, 0)
    assert (team_summary["billed_cents"], team_summary["balance_cents"],
            team_summary["collection_basis_points"]) == (50000, 50000, 0)


def test_team_summary_seeded_away_loser(repo: Repository, demo: dict) -> None:
    team_summary = team_season_summary(repo, 4, season_id=1)
    assert (team_summary["won"], team_summary["lost"], team_summary["scored"],
            team_summary["conceded"]) == (0, 1, 1, 2)
    assert (team_summary["home_played"], team_summary["home_attendance"],
            team_summary["clean_sheets"]) == (0, 0, 0)


def test_team_summary_events_and_collection(repo: Repository, demo: dict) -> None:
    team_fixture = repo.store.query_one(
        "SELECT id FROM fixtures WHERE home_team_id = 2 AND status = 'played'")
    assert team_fixture is not None
    fixture_id = int(team_fixture["id"])
    record_event(repo, {"id": fixture_id}, {"id": 2}, "goal", 44,
                 {"id": 7})
    record_event(repo, {"id": fixture_id}, {"id": 2}, "yellow-card", 70,
                 {"id": 8})
    record_payment(repo, 12500, received_on="2026-09-10", team_id=2)
    team_summary = team_season_summary(repo, 2, season_id=1)
    assert (team_summary["goals_from_events"], team_summary["yellows"],
            team_summary["reds"]) == (1, 1, 0)
    assert (team_summary["paid_cents"], team_summary["balance_cents"]) == (12500, 37500)
    assert team_summary["collection_basis_points"] == 2500


def test_player_summary_events_clearance_and_registration(repo: Repository, demo: dict) -> None:
    player_fixture = repo.store.query_one(
        "SELECT id FROM fixtures WHERE home_team_id = 2 AND status = 'played'")
    assert player_fixture is not None
    record_event(repo, player_fixture, {"id": 2}, "penalty", 80, {"id": 7})
    record_clearance(repo, 7, expires_on="2027-01-01")
    player_summary = player_season_summary(repo, 7, season_id=1, as_of="2026-09-06")
    assert (player_summary["goals"], player_summary["fixtures_with_events"],
            player_summary["approved_registrations"]) == (1, 1, 1)
    assert player_summary["clearance_expires_on"] == "2027-01-01"
    assert player_summary["clearance_current"] is True
    expired_view = player_season_summary(repo, 7, season_id=1,
                                         as_of="2027-01-02")
    assert expired_view["clearance_current"] is False


def test_analytics_refuse_unknown_ids(repo: Repository, demo: dict) -> None:
    with refusal_batch("analytics_refuse_unknown_ids", RefusalError) as case:
        case('not_found', lambda: team_season_summary(repo, 999, season_id=1))
        case("not_found", lambda: team_season_summary(repo, 1, season_id=999))
        case('not_found', lambda: player_season_summary(repo, 999, season_id=1, as_of='2026-09-06'))


def test_division_summary_seeded(repo: Repository, demo: dict) -> None:
    from seasonline.analytics_operations import division_season_summary

    division_summary = division_season_summary(repo, 1, as_of="2026-09-06")
    assert (division_summary["fixtures_total"], division_summary["fixtures_played"],
            division_summary["fixtures_remaining"]) == (6, 2, 4)
    assert division_summary["completion_basis_points"] == 3333
    assert (division_summary["goals"], division_summary["draws"],
            division_summary["attendance_total"]) == (5, 1, 500)
    assert division_summary["goals_per_result_basis_points"] == 25000
    assert (division_summary["active_teams"], division_summary["remaining_with_referee"],
            division_summary["referee_coverage_basis_points"]) == (4, 0, 0)
    later = division_season_summary(repo, 1, as_of="2026-10-01")
    assert later["fixtures_overdue_unplayed"] == 4
    assert later["fixtures_remaining"] == 0


def test_venue_and_league_health_seeded(repo: Repository, demo: dict) -> None:
    from seasonline.analytics_operations import league_health, venue_season_summary

    venue = venue_season_summary(repo, 1, season_id=1)
    assert (venue["fixtures"], venue["played"], venue["pitches_used"],
            venue["match_days"]) == (6, 2, 2, 3)
    assert venue["fixtures_per_match_day_basis_points"] == 20000
    assert (venue["bookings"], venue["booking_income_cents"]) == (0, 0)
    calm = league_health(repo, as_of="2026-09-06")
    assert calm["backlog_items"] == 0 and calm["overdue_balance_cents"] == 0
    stale = league_health(repo, as_of="2026-10-01")
    assert (stale["overdue_invoices"], stale["overdue_balance_cents"]) == (4, 200000)
    assert stale["overdue_unplayed_fixtures"] == 4
    assert stale["backlog_items"] == 8
    assert stale["audit_rows"] > 100 and stale["audit_actors"] == 1
    assert stale["last_audit_at"] == AT
    with refusal_batch("venue_and_league_health_seeded", RefusalError) as case:
        case('not_found', lambda: venue_season_summary(repo, 999, season_id=1))
