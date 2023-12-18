"""Bundle validation views: aggregated row problems, no writes."""

from seasonline import bundle_views, portability
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import AT, refused


def _codes(report: dict) -> list[str]:
    return [problem["code"] for problem in report["problems"]]


def test_validate_clean_demo_bundle(repo: Repository, demo: dict) -> None:
    bundle = portability.export_bundle(repo, exported_at=AT)
    report = bundle_views.validate_bundle_data(
        bundle, current_schema=repo.store.schema_version())
    assert report["ok"] is True and report["problems"] == []
    assert report["entities"]["team"] == 4 and report["rows"] > 40
    assert report["verdict"] == "current" and report["versions_behind"] == 0


def test_validate_aggregates_row_problems(repo: Repository, demo: dict) -> None:
    bundle = portability.export_bundle(repo, exported_at=AT)
    team = bundle["tables"]["team"][0]
    team["status"] = "flying"
    team["mystery"] = 1
    bundle["tables"]["team"].append(dict(team))
    bundle["tables"]["fixture"][0]["home_team_id"] = 4242
    bundle["tables"]["league"][0]["sport"] = "quidditch"
    report = bundle_views.validate_bundle_data(
        bundle, current_schema=repo.store.schema_version())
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
