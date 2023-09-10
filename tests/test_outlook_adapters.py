"""Live standings outlook adapters over stored results."""

from __future__ import annotations

from seasonline import outlook_adapters
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import refused


def test_division_form_report_demo(
        repo: Repository, demo: dict) -> None:
    report = outlook_adapters.division_form_report(
        repo, int(demo["division_id"]), as_of="2026-09-06")
    assert [(row["position"], row["team"], row["points"], row["form"],
             row["form_points"], row["points_per_match"])
            for row in report["teams"]] == [
        (1, "Eastvale Rovers", 3, "W", 3, "3"),
        (2, "Northgate United", 1, "D", 1, "1"),
        (3, "Southport Athletic", 1, "D", 1, "1"),
        (4, "Westfield Town", 0, "L", 0, "0")]
    with refused("proj_window_range", exc=InputError):
        outlook_adapters.division_form_report(
            repo, int(demo["division_id"]), as_of="2026-09-06", window=0)


def test_division_form_report_before_any_result(
        repo: Repository, setup: dict) -> None:
    report = outlook_adapters.division_form_report(
        repo, int(setup["division"]["id"]), as_of="2026-09-01", window=3)
    assert [(row["team"], row["form"], row["form_played"],
             row["points_per_match"]) for row in report["teams"]] == [
        ("Alpha", "", 0, "0"), ("Beta", "", 0, "0")]
