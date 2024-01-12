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


def test_write_season_bundle_mode_and_digest(repo: Repository, demo: dict,
                                             tmp_path) -> None:
    import stat

    from seasonline import portability

    target = tmp_path / "season-1.json"
    written = season_bundle.write_season_bundle(
        repo, int(demo["season_id"]), target,
        exported_at="2026-12-26T00:00:00Z")
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert written["season_id"] == demo["season_id"]
    assert written["rows"] == written["scope"]["rows"]
    reread = portability.read_bundle(target)
    assert portability.bundle_digest(reread) == written["digest"]
    assert written["entities"]["team"] == 4
    assert written["bytes"] == target.stat().st_size


def _exported(repo: Repository, demo: dict, tmp_path) -> object:
    target = tmp_path / "archive.json"
    season_bundle.write_season_bundle(
        repo, int(demo["season_id"]), target,
        exported_at="2026-12-26T00:00:00Z")
    return target


def test_verify_clean_archive(repo: Repository, demo: dict, tmp_path) -> None:
    report = season_bundle.verify_season_bundle(
        repo, int(demo["season_id"]), _exported(repo, demo, tmp_path))
    assert report["ok"] is True and report["scope_ok"] is True
    assert report["missing"] == {} and report["extra"] == {}
    assert report["expected_rows"] > 50


def test_verify_names_missing_and_wrong_scope(repo: Repository, demo: dict,
                                              tmp_path) -> None:
    import json

    target = _exported(repo, demo, tmp_path)
    bundle = json.loads(target.read_text(encoding="utf-8"))
    dropped = bundle["tables"]["fixture"].pop()
    bundle["scope"]["season_id"] = 999
    target.write_text(json.dumps(bundle), encoding="utf-8")
    report = season_bundle.verify_season_bundle(
        repo, int(demo["season_id"]), target)
    assert report["ok"] is False and report["scope_ok"] is False
    assert report["claimed_season_id"] == 999
    assert report["missing"]["fixture"] == [dropped["id"]]


def test_archive_summary_consistent(repo: Repository, demo: dict,
                                    tmp_path) -> None:
    target = _exported(repo, demo, tmp_path)
    summary = season_bundle.archive_summary(target)
    assert summary["consistent"] is True
    assert summary["scope_kind"] == "season"
    assert summary["season_id"] == demo["season_id"]
    assert summary["season_present"] is True
    assert summary["counts"]["team"] == 4
    assert summary["count_mismatches"] == {}
    assert "sponsor" in summary["excluded_entities"]
    assert len(summary["digest"]) == 64


def test_archive_summary_names_count_mismatch(repo: Repository, demo: dict,
                                              tmp_path) -> None:
    import json

    target = _exported(repo, demo, tmp_path)
    bundle = json.loads(target.read_text(encoding="utf-8"))
    bundle["tables"]["team"].pop()
    target.write_text(json.dumps(bundle), encoding="utf-8")
    summary = season_bundle.archive_summary(target)
    assert summary["consistent"] is False
    assert summary["count_mismatches"]["team"] == {"claimed": 4, "actual": 3}
