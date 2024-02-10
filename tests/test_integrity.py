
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
    check_summary_row = check_summary(repo)
    assert check_summary_row["checks"] == 20
    assert check_summary_row["failing"] == 0
    assert check_summary_row["violations"] == 0


def test_seed_refuses_second_run(repo: Repository, demo: dict) -> None:
    outcome = demo
    assert outcome["league_id"] == 1
    assert outcome["team_ids"] == [1, 2, 3, 4]
    assert outcome["fixtures"] == 6
    assert outcome["invoices"] == 4
    with refused("seed_not_empty"):
        seed.seed_demo(repo, actor=ACTOR, at=AT)


def test_seed_standings_exact(repo: Repository, demo: dict) -> None:
    table = standings_on(repo, 1, "2026-09-30")
    assert [(row["team"], row["points"]) for row in table] == [
        ("Eastvale Rovers", 3), ("Northgate United", 1),
        ("Southport Athletic", 1), ("Westfield Town", 0),
    ]
    assert table[-1]["zone"] == "relegation"


def test_planted_self_play_detected(repo: Repository, setup: dict, fixture: dict) -> None:
    # Drift the domain layer would refuse, planted directly in storage.
    repo.store.execute(
        "UPDATE fixtures SET away_team_id = home_team_id WHERE id = ?",
        (int(fixture["id"]),),
    )
    rows = check_violations(repo)
    assert rows["fixture-self-play"] == 1
    drift_check_summary = check_summary(repo)
    assert "fixture-self-play" in drift_check_summary["failing_checks"]


def test_planted_invoice_drift_detected(repo: Repository, demo: dict) -> None:
    repo.store.execute(
        "UPDATE invoices SET balance_cents = balance_cents + 1 WHERE id = 1"
    )
    rows = check_violations(repo)
    failing = {name for name, count in rows.items() if count}
    assert failing  # some invoice-drift check must fire
    assert any("invoice" in name or "balance" in name or "payment" in name
               for name in failing)
