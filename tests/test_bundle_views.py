"""Bundle validation views: aggregated row problems, no writes."""

from seasonline import bundle_views, portability
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import AT, refused


def _exported(repo: Repository) -> dict:
    return portability.export_bundle(repo, exported_at=AT)


def _plan(repo: Repository, bundle: dict) -> dict:
    return bundle_views.plan_bundle_data(
        bundle, current_schema=repo.store.schema_version())


def _validate(repo: Repository, bundle: dict) -> dict:
    return bundle_views.validate_bundle_data(
        bundle, current_schema=repo.store.schema_version())


def _codes(report: dict) -> list[str]:
    return [problem["code"] for problem in report["problems"]]


def test_validate_clean_demo_bundle(repo: Repository, demo: dict) -> None:
    bundle = _exported(repo)
    report = _validate(repo, bundle)
    assert report["ok"] is True and report["problems"] == []
    assert report["entities"]["team"] == 4 and report["rows"] > 40
    assert report["verdict"] == "current" and report["versions_behind"] == 0


def test_validate_aggregates_row_problems(repo: Repository, demo: dict) -> None:
    bundle = _exported(repo)
    team = bundle["tables"]["team"][0]
    team["status"] = "flying"
    team["mystery"] = 1
    bundle["tables"]["team"].append(dict(team))
    bundle["tables"]["fixture"][0]["home_team_id"] = 4242
    bundle["tables"]["league"][0]["sport"] = "quidditch"
    report = _validate(repo, bundle)
    assert report["ok"] is False
    assert {"status_unknown", "unknown_field", "id_duplicate",
            "duplicate_unique", "ref_dangling", "field_choice"} <= set(_codes(report))


def test_validate_refuses_structural_defects(repo: Repository) -> None:
    schema = repo.store.schema_version()
    with refused("bundle_format", InputError):
        bundle_views.validate_bundle_data({"format": "x/9"}, current_schema=schema)
    future = {"format": portability.BUNDLE_FORMAT,
              "schema_version": schema + 1, "tables": {}}
    with refused("bundle_version_future", InputError):
        bundle_views.validate_bundle_data(future, current_schema=schema)
    unknown = {"format": portability.BUNDLE_FORMAT, "schema_version": schema,
               "tables": {"spaceship": []}}
    with refused("bundle_unknown_entity", InputError):
        bundle_views.validate_bundle_data(unknown, current_schema=schema)


def test_validate_file_uses_live_ids(repo: Repository, tmp_path, demo: dict) -> None:
    path = tmp_path / "bundle.json"
    portability.write_bundle(repo, path, exported_at=AT)
    report = bundle_views.validate_bundle_file(repo, path)
    assert report["ok"] is True
    assert bundle_views.live_ids(repo)["team"] == {1, 2, 3, 4}


def test_plan_orders_parents_before_children(repo: Repository, demo: dict) -> None:
    bundle = _exported(repo)
    plan = _plan(repo, bundle)
    order = [step["entity"] for step in plan["steps"]]
    assert order.index("league") < order.index("season") < order.index("division")
    assert order.index("division") < order.index("team") < order.index("fixture")
    assert plan["ok"] is True and plan["partial_predicted"] is False
    assert plan["total_rows"] == plan["total_savepoints"] == plan["expected_audit_rows"]
    team_step = next(step for step in plan["steps"] if step["entity"] == "team")
    assert team_step["rows"] == 4 and team_step["remapped_id_range"] == [1, 4]
    assert team_step["references"] == {"division": 4, "venue": 4}


def test_plan_predicts_partial_from_problems(repo: Repository, demo: dict) -> None:
    bundle = _exported(repo)
    bundle["tables"]["team"][0]["status"] = "flying"
    plan = _plan(repo, bundle)
    assert plan["ok"] is False and plan["partial_predicted"] is True
    assert plan["problem_count"] >= 1


def test_manifest_digest_and_histograms(repo: Repository, tmp_path, demo: dict) -> None:
    path = tmp_path / "manifest.json"
    written = portability.write_bundle(repo, path, exported_at=AT)
    manifest = bundle_views.manifest_bundle_file(path)
    assert manifest["digest"] == written["digest"]
    assert manifest["bytes"] == written["bytes"] and manifest["mode"] == "0o600"
    assert manifest["entities"]["team"]["rows"] == 4
    assert manifest["entities"]["team"]["id_range"] == [1, 4]
    assert manifest["entities"]["fixture"]["statuses"] == {"played": 2, "scheduled": 4}
    assert "division_id" in manifest["entities"]["team"]["fields"]
    assert manifest["rows"] == written["rows"]


def test_manifest_digest_ignores_formatting(repo: Repository, demo: dict) -> None:
    bundle = _exported(repo)
    assert portability.bundle_digest(bundle) == \
        bundle_views.bundle_manifest(bundle)["digest"]
    bundle["tables"]["team"][0]["name"] = "Renamed Rovers"
    assert bundle_views.bundle_manifest(bundle)["digest"] != \
        portability.bundle_digest(_exported(repo))


def test_export_page_walks_filtered_rows(repo: Repository, demo: dict) -> None:
    first = bundle_views.export_page(repo, entity="team", limit=3)
    assert first["returned"] == 3 and first["total"] == 4
    assert first["has_more"] is True and first["next_offset"] == 3
    rest = bundle_views.export_page(repo, entity="team", limit=3, offset=3)
    assert rest["returned"] == 1 and rest["has_more"] is False
    assert rest["next_offset"] is None
    played = bundle_views.export_page(repo, entity="fixture", status="played")
    assert played["total"] == 2
    assert all(row["status"] == "played" for row in played["rows"])
    by_name = bundle_views.export_page(repo, entity="team", order_by="name",
                                       descending=True)
    names = [row["name"] for row in by_name["rows"]]
    assert names == sorted(names, reverse=True)


def test_export_page_refuses_bad_paging(repo: Repository, demo: dict) -> None:
    cases = [("bundle_unknown_entity", {"entity": "spaceship"}),
             ("page_limit", {"entity": "team", "limit": 0}),
             ("page_limit", {"entity": "team", "limit": 1001}),
             ("page_offset", {"entity": "team", "offset": -1}),
             ("page_order", {"entity": "team", "order_by": "id; DROP TABLE teams"}),
             ("status_unknown", {"entity": "team", "status": "flying"})]
    for code, kwargs in cases:
        with refused(code, InputError):
            bundle_views.export_page(repo, **kwargs)
