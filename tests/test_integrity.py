import pytest

from seasonline import domain_integrity, domain_standings, seed
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_fixture


def test_seeded_demo_is_clean(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    summary = domain_integrity.check_summary(repo)
    assert summary["checks"] == 20
    assert summary["failing"] == 0
    assert summary["violations"] == 0


def test_seed_refuses_second_run(repo: Repository) -> None:
    outcome = seed.seed_demo(repo, actor=ACTOR, at=AT)
    assert outcome["league_id"] == 1
    assert outcome["team_ids"] == [1, 2, 3, 4]
    assert outcome["fixtures"] == 6
    assert outcome["invoices"] == 4
    with pytest.raises(RefusalError) as caught:
        seed.seed_demo(repo, actor=ACTOR, at=AT)
    assert caught.value.code == "seed_not_empty"


def test_seed_standings_exact(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    table = domain_standings.standings(repo, 1, as_of="2026-09-30")
    assert [(row["team"], row["points"]) for row in table] == [
        ("Eastvale Rovers", 3), ("Northgate United", 1),
        ("Southport Athletic", 1), ("Westfield Town", 0),
    ]
    assert table[-1]["zone"] == "relegation"


def test_planted_self_play_detected(repo: Repository) -> None:
    setup = league_setup(repo)
    fixture = make_fixture(repo, setup)
    # Drift the domain layer would refuse, planted directly in storage.
    repo.store.execute(
        "UPDATE fixtures SET away_team_id = home_team_id WHERE id = ?",
        (int(fixture["id"]),),
    )
    rows = {row["check"]: row["violations"]
            for row in domain_integrity.run_checks(repo)}
    assert rows["fixture-self-play"] == 1
    summary = domain_integrity.check_summary(repo)
    assert "fixture-self-play" in summary["failing_checks"]


def test_planted_invoice_drift_detected(repo: Repository) -> None:
    seed.seed_demo(repo, actor=ACTOR, at=AT)
    repo.store.execute(
        "UPDATE invoices SET balance_cents = balance_cents + 1 WHERE id = 1"
    )
    rows = {row["check"]: row["violations"]
            for row in domain_integrity.run_checks(repo)}
    failing = {name for name, count in rows.items() if count}
    assert failing  # some invoice-drift check must fire
    assert any("invoice" in name or "balance" in name or "payment" in name
               for name in failing)
