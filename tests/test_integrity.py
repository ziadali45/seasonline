
from seasonline import seed
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    check_summary,
    check_violations,
    refused,
    standings_on,
)


def test_seeded_demo_is_clean(repo: Repository, demo: dict) -> None:
    test_check_summary_row = check_summary(repo)
    assert test_check_summary_row["checks"] == 20
    assert test_check_summary_row["failing"] == 0
    assert test_check_summary_row["violations"] == 0


def test_seed_refuses_second_run(repo: Repository, demo: dict) -> None:
    test_outcome = demo
    assert test_outcome["league_id"] == 1
    assert test_outcome["team_ids"] == [1, 2, 3, 4]
    assert test_outcome["fixtures"] == 6
    assert test_outcome["invoices"] == 4
    with refused("seed_not_empty"):
        seed.seed_demo(repo, actor=ACTOR, at=AT)


def test_seed_standings_exact(repo: Repository, demo: dict) -> None:
    test_table = standings_on(repo, 1, "2026-09-30")
    assert [(test_row["team"], test_row["points"]) for test_row in test_table] == [
        ("Eastvale Rovers", 3), ("Northgate United", 1),
        ("Southport Athletic", 1), ("Westfield Town", 0),
    ]
    assert test_table[-1]["zone"] == "relegation"


def test_planted_self_play_detected(repo: Repository, setup: dict, fixture: dict) -> None:
    # Drift the domain layer would refuse, planted directly in storage.
    repo.store.execute("UPDATE fixtures SET away_team_id = home_team_id WHERE id = ?",
        (int(fixture["id"]),),
    )
    test_rows = check_violations(repo)
    assert test_rows["fixture-self-play"] == 1
    test_drift_check_summary = check_summary(repo)
    assert "fixture-self-play" in test_drift_check_summary["failing_checks"]


def test_planted_invoice_drift_detected(repo: Repository, demo: dict) -> None:
    repo.store.execute("UPDATE invoices SET balance_cents = balance_cents + 1 WHERE id = 1"
    )
    test_rows = check_violations(repo)
    test_failing = {test_name for test_name, test_count in test_rows.items() if test_count}
    assert test_failing  # some invoice-drift check must fire
    assert any("invoice" in test_name or "balance" in test_name or "payment" in test_name
               for test_name in test_failing)
