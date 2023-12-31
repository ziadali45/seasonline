"""Season scope closure: children in, reference parents in, rest out."""

from seasonline import bundle_views, season_bundle
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import refused


def test_scope_counts_demo_season(repo: Repository, demo: dict) -> None:
    scope = season_bundle.season_scope(repo, int(demo["season_id"]))
    counts = scope["counts"]
    assert counts["season"] == 1 and counts["league"] == 1
    assert counts["division"] == 1 and counts["team"] == 4
    assert counts["fixture"] == 6 and counts["registration"] == 24
    assert counts["player"] == 24 and counts["venue"] == 1
    assert "sponsor" in scope["excluded_entities"]
    assert "medical-clearance" in scope["excluded_entities"]
    assert scope["rows"] == sum(counts.values())


def test_bundle_is_import_shaped_and_valid(repo: Repository,
                                            demo: dict) -> None:
    bundle = season_bundle.season_bundle(
        repo, int(demo["season_id"]), exported_at="2026-12-26T00:00:00Z")
    assert bundle["scope"]["kind"] == "season"
    assert len(bundle["tables"]["team"]) == 4
    assert bundle["tables"]["sponsor"] == []
    verdict = bundle_views.validate_bundle_data(
        bundle, current_schema=repo.store.schema_version(), existing_ids={})
    assert verdict["ok"] is True, verdict["problems"]


def test_scope_refuses_unknown_season(repo: Repository, demo: dict) -> None:
    with refused("season_not_found", RefusalError):
        season_bundle.season_scope(repo, 999)
    with refused("season_id_invalid", InputError):
        season_bundle.season_scope(repo, 0)
