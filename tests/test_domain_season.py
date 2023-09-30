"""Season facts and phase view over a seeded league setup."""

from seasonline import domain_season
from seasonline.repository import Repository
from tests.factories import make_fixture, setup_ids


def test_facts_count_divisions_teams_and_fixtures(
        repo: Repository, setup: dict) -> None:
    ids = setup_ids(setup)
    before = domain_season.season_facts(repo, ids["season"])
    assert (before.divisions, before.short_divisions) == (1, 0)
    assert before.fixtures_total == 0
    assert before.divisions_without_fixtures == 1
    make_fixture(repo, setup)
    after = domain_season.season_facts(repo, ids["season"])
    assert after.fixtures_total == 1
    assert after.unsettled_fixtures == 1
    assert after.divisions_without_fixtures == 0
    assert after.fixtures_without_venue == 0
    assert after.played_fixtures == 0


def test_phase_view_names_phase_targets_and_blockers(
        repo: Repository, setup: dict) -> None:
    view = domain_season.season_phase(
        repo, setup_ids(setup)["season"], as_of="2026-09-05")
    assert view["phase"] == "play"  # factory seasons start active
    assert view["status"] == "active"
    assert view["next_phase"] == "playoffs"
    assert view["targets"] == {"playoffs": ["no_bracket_declared",
                                            "no_fixtures_played"]}
    facts = view["facts"]
    assert isinstance(facts, dict) and facts["divisions"] == 1
