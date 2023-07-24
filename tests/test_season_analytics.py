"""Season analytics against the deterministic demo seed, then enriched."""

from __future__ import annotations

from seasonline import domain_compliance, domain_payments, domain_results, seed
from seasonline.repository import Repository
from seasonline.season_analytics import player_season_summary, team_season_summary
from tests.factories import ACTOR, AT, refused


def _seeded(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)


def test_team_summary_seeded_leader(repo: Repository) -> None:
    _seeded(repo)
    summary = team_season_summary(repo, 2, season_id=1)
    assert summary["team"] == "Eastvale Rovers"
    assert (summary["played"], summary["won"], summary["drawn"],
            summary["lost"]) == (1, 1, 0, 0)
    assert (summary["scored"], summary["conceded"],
            summary["points_from_results"]) == (2, 1, 3)
    assert (summary["home_played"], summary["home_attendance"]) == (1, 250)
    assert (summary["squad_approved"], summary["squad_pending"]) == (6, 0)
    assert (summary["billed_cents"], summary["balance_cents"],
            summary["collection_basis_points"]) == (50000, 50000, 0)


def test_team_summary_seeded_away_loser(repo: Repository) -> None:
    _seeded(repo)
    summary = team_season_summary(repo, 4, season_id=1)
    assert (summary["won"], summary["lost"], summary["scored"],
            summary["conceded"]) == (0, 1, 1, 2)
    assert (summary["home_played"], summary["home_attendance"],
            summary["clean_sheets"]) == (0, 0, 0)


def test_team_summary_events_and_collection(repo: Repository) -> None:
    _seeded(repo)
    fixture = repo.store.query_one(
        "SELECT id FROM fixtures WHERE home_team_id = 2 AND status = 'played'")
    assert fixture is not None
    fixture_id = int(fixture["id"])
    domain_results.record_event(repo, fixture_id, team_id=2, event_type="goal",
                                minute=44, actor=ACTOR, at=AT, player_id=7)
    domain_results.record_event(repo, fixture_id, team_id=2,
                                event_type="yellow-card", minute=70,
                                actor=ACTOR, at=AT, player_id=8)
    domain_payments.record_payment(repo, received_on="2026-09-10",
                                   amount_cents=12500, actor=ACTOR, at=AT,
                                   team_id=2)
    summary = team_season_summary(repo, 2, season_id=1)
    assert (summary["goals_from_events"], summary["yellows"],
            summary["reds"]) == (1, 1, 0)
    assert (summary["paid_cents"], summary["balance_cents"]) == (12500, 37500)
    assert summary["collection_basis_points"] == 2500


def test_player_summary_events_clearance_and_registration(
        repo: Repository) -> None:
    _seeded(repo)
    fixture = repo.store.query_one(
        "SELECT id FROM fixtures WHERE home_team_id = 2 AND status = 'played'")
    assert fixture is not None
    domain_results.record_event(repo, int(fixture["id"]), team_id=2,
                                event_type="penalty", minute=80, actor=ACTOR,
                                at=AT, player_id=7)
    domain_compliance.record_clearance(
        repo, player_id=7, cleared_on="2026-08-01", expires_on="2027-01-01",
        actor=ACTOR, at=AT)
    summary = player_season_summary(repo, 7, season_id=1, as_of="2026-09-06")
    assert (summary["goals"], summary["fixtures_with_events"],
            summary["approved_registrations"]) == (1, 1, 1)
    assert summary["clearance_expires_on"] == "2027-01-01"
    assert summary["clearance_current"] is True
    expired_view = player_season_summary(repo, 7, season_id=1,
                                         as_of="2027-01-02")
    assert expired_view["clearance_current"] is False


def test_analytics_refuse_unknown_ids(repo: Repository) -> None:
    _seeded(repo)
    with refused("not_found"):
        team_season_summary(repo, 999, season_id=1)
    with refused("not_found"):
        team_season_summary(repo, 1, season_id=999)
    with refused("not_found"):
        player_season_summary(repo, 999, season_id=1, as_of="2026-09-06")


def test_division_summary_seeded(repo: Repository) -> None:
    from seasonline.analytics_operations import division_season_summary

    _seeded(repo)
    summary = division_season_summary(repo, 1, as_of="2026-09-06")
    assert (summary["fixtures_total"], summary["fixtures_played"],
            summary["fixtures_remaining"]) == (6, 2, 4)
    assert summary["completion_basis_points"] == 3333
    assert (summary["goals"], summary["draws"],
            summary["attendance_total"]) == (5, 1, 500)
    assert summary["goals_per_result_basis_points"] == 25000
    assert (summary["active_teams"], summary["remaining_with_referee"],
            summary["referee_coverage_basis_points"]) == (4, 0, 0)
    later = division_season_summary(repo, 1, as_of="2026-10-01")
    assert later["fixtures_overdue_unplayed"] == 4
    assert later["fixtures_remaining"] == 0


def test_venue_and_league_health_seeded(repo: Repository) -> None:
    from seasonline.analytics_operations import league_health, venue_season_summary

    _seeded(repo)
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
    with refused("not_found"):
        venue_season_summary(repo, 999, season_id=1)
