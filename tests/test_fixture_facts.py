"""Shared fixture facts over a seeded season."""

from seasonline.fixture_facts import gate_fixtures, media_fixtures, season_fixture_rows, team_points
from seasonline.repository import Repository
from tests.factories import make_fixture


def test_fixture_rows_map_to_gate_and_media_facts(repo: Repository, setup: dict) -> None:
    fact_fixture = make_fixture(repo, setup)
    fact_rows = season_fixture_rows(repo, int(setup["season"]["id"]))
    assert [row["fixture_id"] for row in fact_rows] == [fact_fixture["id"]]
    fact_gate = gate_fixtures(fact_rows)[0]
    assert fact_gate.gate_home == setup["teams"][0]["name"]
    assert fact_gate.gate_attendance is None
    fact_media = media_fixtures(fact_rows, team_points(repo, int(setup["season"]["id"])))[0]
    assert fact_media.media_kickoff_minutes == 900
    assert fact_media.media_home_points == 0
