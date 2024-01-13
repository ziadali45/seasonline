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

    clean_archive = _exported(repo, demo, tmp_path)
    bundle = json.loads(clean_archive.read_text(encoding="utf-8"))
    dropped = bundle["tables"]["fixture"].pop()
    bundle["scope"]["season_id"] = 999
    clean_archive.write_text(json.dumps(bundle), encoding="utf-8")
    report = season_bundle.verify_season_bundle(
        repo, int(demo["season_id"]), clean_archive)
    assert report["ok"] is False and report["scope_ok"] is False
    assert report["claimed_season_id"] == 999
    assert report["missing"]["fixture"] == [dropped["id"]]


def test_archive_summary_consistent(repo: Repository, demo: dict,
                                    tmp_path) -> None:
    tampered_archive = _exported(repo, demo, tmp_path)
    consistent_summary = season_bundle.archive_summary(tampered_archive)
    assert consistent_summary["consistent"] is True
    assert consistent_summary["scope_kind"] == "season"
    assert consistent_summary["season_id"] == demo["season_id"]
    assert consistent_summary["season_present"] is True
    assert consistent_summary["counts"]["team"] == 4
    assert consistent_summary["count_mismatches"] == {}
    assert "sponsor" in consistent_summary["excluded_entities"]
    assert len(consistent_summary["digest"]) == 64


def test_archive_summary_names_count_mismatch(repo: Repository, demo: dict,
                                              tmp_path) -> None:
    import json

    summary_archive = _exported(repo, demo, tmp_path)
    bundle = json.loads(summary_archive.read_text(encoding="utf-8"))
    bundle["tables"]["team"].pop()
    summary_archive.write_text(json.dumps(bundle), encoding="utf-8")
    mismatch_summary = season_bundle.archive_summary(summary_archive)
    assert mismatch_summary["consistent"] is False
    assert mismatch_summary["count_mismatches"]["team"] == {"claimed": 4, "actual": 3}


def test_archive_readiness_ready(repo: Repository, demo: dict, tmp_path) -> None:
    mismatch_archive = _exported(repo, demo, tmp_path)
    archive_ready = season_bundle.archive_readiness(
        repo, int(demo["season_id"]), mismatch_archive)
    assert archive_ready["ready"] is True and archive_ready["blockers"] == []
    assert archive_ready["rows"] == archive_ready["expected_rows"]
    assert archive_ready["consistent"] is True and archive_ready["scope_ok"] is True
    assert len(archive_ready["digest"]) == 64
    assert archive_ready["count_mismatches"] == {}
    assert "sponsor" in archive_ready["excluded_entities"]


def test_archive_readiness_blocked_missing(repo: Repository, demo: dict,
                                           tmp_path) -> None:
    import json

    blocked_archive = _exported(repo, demo, tmp_path)
    bundle = json.loads(blocked_archive.read_text(encoding="utf-8"))
    bundle["tables"]["fixture"].pop()
    blocked_archive.write_text(json.dumps(bundle), encoding="utf-8")
    archive_blocked = season_bundle.archive_readiness(
        repo, int(demo["season_id"]), blocked_archive)
    assert archive_blocked["ready"] is False
    assert "archive_inconsistent" in archive_blocked["blockers"]
    assert "missing_rows:fixture" in archive_blocked["blockers"]
    assert archive_blocked["missing"]["fixture"]


def test_archive_readiness_unknown_season_refuses(repo: Repository,
                                                  demo: dict, tmp_path) -> None:
    archive_path = _exported(repo, demo, tmp_path)
    with refused("season_not_found", RefusalError):
        season_bundle.archive_readiness(repo, 999, archive_path)


def test_archive_readiness_scope_mismatch_blocked(repo: Repository,
                                                  demo: dict, tmp_path) -> None:
    import json

    scoped_archive = _exported(repo, demo, tmp_path)
    payload = json.loads(scoped_archive.read_text(encoding="utf-8"))
    payload["scope"]["season_id"] = 999
    scoped_archive.write_text(json.dumps(payload), encoding="utf-8")
    mismatch = season_bundle.archive_readiness(
        repo, int(demo["season_id"]), scoped_archive)
    assert mismatch["ready"] is False
    assert mismatch["scope_ok"] is False
    assert "scope_mismatch" in mismatch["blockers"]
