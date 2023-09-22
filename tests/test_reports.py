from seasonline import reports
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import refused

PARAMS = {"as_of": "2026-09-30", "division_id": 1, "season_id": 1, "team_id": 1}


def test_every_report_runs_on_seeded_demo(repo: Repository, demo: dict) -> None:
    assert len(reports.REPORTS) == 23
    for report in reports.REPORTS:
        params = {name: PARAMS[name] for name in report.params}
        rows = reports.run_report(repo, report.name, params)
        assert isinstance(rows, list), report.name


def test_fixtures_and_results_exact_rows(repo: Repository, demo: dict) -> None:
    fixtures = reports.run_report(
        repo, "fixtures-by-round", {"division_id": 1}
    )
    assert len(fixtures) == 6
    assert fixtures[0]["home_team"] == "Eastvale Rovers"
    assert fixtures[0]["status"] == "played"
    results = reports.run_report(
        repo, "results-recent", {"division_id": 1, "as_of": "2026-09-30"}
    )
    assert len(results) == 2
    scores = {(row["home_team"], row["home_score"], row["away_score"])
              for row in results}
    assert ("Eastvale Rovers", 2, 1) in scores


def test_fee_collection_exact_totals(repo: Repository, demo: dict) -> None:
    rows = reports.run_report(repo, "fee-collection", {"season_id": 1})
    assert len(rows) == 1
    row = rows[0]
    assert row["invoices"] == 4
    assert row["billed_cents"] == row["balance_cents"]
    assert row["paid_cents"] == 0


def test_report_param_refusals(repo: Repository, demo: dict) -> None:
    with refused("report_unknown", InputError):
        reports.run_report(repo, "no-such-report", {})
    with refused("report_param_missing", InputError):
        reports.run_report(repo, "fixtures-by-round", {})
    with refused("report_param_unknown", InputError):
        reports.run_report(
            repo, "fixtures-by-round", {"division_id": 1, "bogus": 2}
        )
    with refused("date_format", InputError):
        reports.run_report(
            repo, "upcoming-fixtures",
            {"division_id": 1, "as_of": "30/09/2026"},
        )
