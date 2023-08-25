"""Live planning adapters: officials ranked from stored rows."""

from __future__ import annotations

from seasonline import domain_officials, planning_adapters
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, refused


def _official(repo: Repository, name: str, **overrides: object) -> dict:
    fields: dict[str, object] = {"full_name": name, "role": "referee",
                                 "qualification_level": 6}
    status = str(overrides.pop("status", "active"))
    fields.update(overrides)
    return repo.create("official", fields, actor=ACTOR, at=AT,
                       status=status)


def test_official_recommendations_rank_and_explain(
        repo: Repository, setup: dict, fixture: dict) -> None:
    senior = _official(repo, "Senior Ref", max_travel_km=50)
    junior = _official(repo, "Junior Ref", qualification_level=2)
    affiliated = _official(
        repo, "Club Ref", affiliated_team_id=setup["teams"][0]["id"])
    suspended = _official(repo, "Banned Ref", status="suspended")
    distant = _official(repo, "Far Ref", max_travel_km=20)
    unknown = _official(repo, "Mystery Ref")
    result = planning_adapters.official_recommendations(
        repo, int(fixture["id"]),
        travel_km={int(senior["id"]): 10, int(junior["id"]): 5,
                   int(affiliated["id"]): 5, int(suspended["id"]): 5,
                   int(distant["id"]): 30})
    # Tier 1 referee needs level 5; senior surplus one grade.
    assert result["ranked"] == [{
        "official_id": senior["id"], "official": "Senior Ref", "total": 74,
        "level_points": 34, "travel_points": 20, "rest_points": 20,
        "familiarity_points": 0}]
    assert [(row["official"], row["reason"])
            for row in result["refused"]] == [
        ("Junior Ref", "level_below_required"),
        ("Club Ref", "affiliated_with_playing_team"),
        ("Banned Ref", "official_not_active"),
        ("Far Ref", "travel_over_max"),
        ("Mystery Ref", "travel_unknown")]
    assert unknown["id"] == result["refused"][-1]["official_id"]
    assert result["crew"] == {
        "required": [["referee", 1], ["assistant", 2],
                     ["fourth_official", 1]],
        "missing": [["referee", 1], ["assistant", 2],
                    ["fourth_official", 1]],
        "surplus": [], "complete": False,
        "completeness_basis_points": 0, "assessors_assigned": 0}


def test_official_recommendations_after_assignment(
        repo: Repository, setup: dict, fixture: dict) -> None:
    senior = _official(repo, "Senior Ref")
    domain_officials.assign_official(
        repo, fixture_id=int(fixture["id"]),
        official_id=int(senior["id"]), assignment_role="referee",
        actor=ACTOR, at=AT, fee_cents=5000, travel_km=10)
    result = planning_adapters.official_recommendations(
        repo, int(fixture["id"]), travel_km={int(senior["id"]): 10})
    assert result["ranked"] == []
    assert result["refused"] == [{
        "official_id": senior["id"], "official": "Senior Ref",
        "reason": "already_assigned"}]
    assert result["crew"]["missing"] == [["assistant", 2],
                                         ["fourth_official", 1]]
    assert result["crew"]["completeness_basis_points"] == 2500


def test_official_recommendations_refuse_unknown_role(
        repo: Repository, setup: dict, fixture: dict) -> None:
    with refused("unknown_role", exc=InputError):
        planning_adapters.official_recommendations(
            repo, int(fixture["id"]), travel_km={}, role="assessor")
