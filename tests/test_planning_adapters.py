"""Live planning adapters: officials ranked from stored rows."""

from __future__ import annotations

from seasonline import planning_adapters
from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, assign_official, make_official, refused


def test_official_recommendations_rank_and_explain(
        repo: Repository, setup: dict, fixture: dict) -> None:
    senior = make_official(repo, "Senior Ref", max_travel_km=50)
    junior = make_official(repo, "Junior Ref", qualification_level=2)
    affiliated = make_official(
        repo, "Club Ref", affiliated_team_id=setup["teams"][0]["id"])
    suspended = make_official(repo, "Banned Ref", status="suspended")
    distant = make_official(repo, "Far Ref", max_travel_km=20)
    unknown = make_official(repo, "Mystery Ref")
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
    senior = make_official(repo, "Senior Ref")
    assign_official(repo, fixture, senior, fee_cents=5000, travel_km=10)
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


def test_arrears_ageing_report_buckets_demo_invoices( repo: Repository, demo: dict) -> None:
    # Four team invoices of 50000, issued 2026-08-20, due 2026-09-19.
    current = planning_adapters.arrears_ageing_report(
        repo, as_of="2026-09-19")
    assert current["invoice_count"] == 4
    assert current["oldest_due_on"] == "2026-09-19"
    assert current["total_cents"] == 200000
    assert current["buckets"][0] == {
        "label": "current", "cents": 200000, "count": 4}
    aged = planning_adapters.arrears_ageing_report(
        repo, as_of="2026-10-01", season_id=int(demo["season_id"]))
    assert aged["buckets"][1] == {
        "label": "days_1_30", "cents": 200000, "count": 4}
    assert aged["buckets"][0]["cents"] == 0
    ancient = planning_adapters.arrears_ageing_report(
        repo, as_of="2026-12-31",
        team_id=int(demo["team_ids"][0]))
    assert ancient["invoice_count"] == 1
    assert ancient["buckets"][-1] == {
        "label": "over_90", "cents": 50000, "count": 1}
    with refused("not_found"):
        planning_adapters.arrears_ageing_report(
            repo, as_of="2026-10-01", team_id=999999)


def test_expiry_report_merges_documents_and_clearances( repo: Repository, setup: dict,
        player: dict) -> None:
    league_id = int(setup["league"]["id"])
    soon = repo.create("document", {
        "owner_type": "league", "owner_id": league_id,
        "title": "Insurance", "document_type": "insurance",
        "issued_on": "2026-01-01", "expires_on": "2026-09-05",
    }, actor=ACTOR, at=AT, status="valid")
    repo.create("document", {
        "owner_type": "league", "owner_id": league_id,
        "title": "Old licence", "document_type": "licence",
        "issued_on": "2025-01-01", "expires_on": "2026-08-01",
    }, actor=ACTOR, at=AT, status="superseded")
    clearance = repo.create("medical-clearance", {
        "player_id": player["id"], "cleared_on": "2026-08-01",
        "expires_on": "2026-09-20", "provider": "Clinic",
    }, actor=ACTOR, at=AT, status="valid")
    report = planning_adapters.expiry_report(repo, as_of="2026-09-01")
    assert report["total"] == 2
    by_label = {bucket["label"]: bucket for bucket in report["buckets"]}
    assert by_label["expired"]["count"] == 0
    assert by_label["due_within_7_days"]["items"] == [{
        "kind": "document", "id": soon["id"],
        "expires_on": "2026-09-05", "days_until": 4}]
    assert by_label["due_within_30_days"]["items"] == [{
        "kind": "clearance", "id": clearance["id"],
        "expires_on": "2026-09-20", "days_until": 19}]
    assert by_label["later"]["count"] == 0
    with refused("invalid_horizons", exc=InputError):
        planning_adapters.expiry_report(
            repo, as_of="2026-09-01", horizons=(30, 7))


def test_candidate_split_refusal_order() -> None:
    from datetime import datetime

    from seasonline.recommendation_adapters import (
        _AssignmentPicture,
        _candidate_split,
    )

    picture = _AssignmentPicture(
        busy=frozenset(), last_end={}, already=frozenset({1}),
        crew_roles=(), assessors=0, familiar={})
    officials = [
        {"id": 1, "qualification_level": 5, "max_travel_km": None,
         "affiliated_team_id": None, "status": "active"},
        {"id": 2, "qualification_level": 5, "max_travel_km": 10,
         "affiliated_team_id": None, "status": "active"},
        {"id": 3, "qualification_level": 5, "max_travel_km": 10,
         "affiliated_team_id": None, "status": "active"},
        {"id": 4, "qualification_level": 5, "max_travel_km": 10,
         "affiliated_team_id": 7, "status": "active"},
    ]
    candidates, refused = _candidate_split(
        officials, picture, {2: 40, 4: 5}, datetime(2026, 9, 5, 15, 0))
    assert refused == [(1, "already_assigned"), (2, "travel_over_max"),
                       (3, "travel_unknown")]
    assert [item.official_id for item in candidates] == [4]
    assert candidates[0].affiliated_team_id == 7
