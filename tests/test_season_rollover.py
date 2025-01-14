"""Season rollover plan: carry, reset, archive and blockers."""

from datetime import date

from seasonline.errors import InputError
from seasonline.season_rollover import RolloverCount, rollover_plan
from tests.factories import assert_refusals

ENDS = date(2027, 5, 29)


def test_rollover_plan_exact_dispositions() -> None:
    plan = rollover_plan([RolloverCount("venue", 4), RolloverCount("team", 12),
        RolloverCount("fixture", 132, 0), RolloverCount("result", 132),
        RolloverCount("registration", 300, 300),], as_of=date(2027, 6, 1), season_ends_on=ENDS)
    assert plan.plan_ready is True
    assert (plan.plan_carry_rows, plan.plan_reset_rows, plan.plan_archive_rows) == (4, 312, 264)
    by_entity = {line.line_entity: line for line in plan.plan_lines}
    assert by_entity["venue"].line_disposition == "carry"
    assert by_entity["team"].line_disposition == "reset"
    assert by_entity["fixture"].line_share_bp == 2275


def test_rollover_blockers_accumulate() -> None:
    blocked_plan = rollover_plan([RolloverCount("discipline-case", 9, 2),
        RolloverCount("invoice", 40, 3), RolloverCount("fixture", 132, 1),
    ], as_of=date(2027, 5, 1), season_ends_on=ENDS)
    assert blocked_plan.plan_ready is False
    assert blocked_plan.plan_blockers == ("season_not_ended:2027-05-29", "open_discipline_cases:2",
        "unsettled_invoices:3", "unplayed_fixtures:1")


def test_rollover_refusals() -> None:
    rollover_cases = [("rollover_counts_empty", lambda: rollover_plan(
            [], as_of=ENDS, season_ends_on=ENDS)),
        ("rollover_entity_unknown", lambda: rollover_plan(
            [RolloverCount("mascot", 1)], as_of=ENDS, season_ends_on=ENDS)),
        ("rollover_counts", lambda: rollover_plan(
            [RolloverCount("team", 2, 3)], as_of=ENDS, season_ends_on=ENDS)),]
    assert_refusals(tuple(rollover_cases), InputError)


def test_archive_completeness_exact_gaps() -> None:
    from seasonline.season_rollover import archive_completeness

    audit = archive_completeness([RolloverCount("fixture", 132), RolloverCount("result", 132),
         RolloverCount("award", 5)], [RolloverCount("fixture", 132), RolloverCount("result", 130),
         RolloverCount("incident", 2)])
    assert audit.audit_complete is False
    assert audit.audit_problem_entities == ("award", "incident", "result")
    assert audit.audit_completeness_bp == 9739
    by_entity = {line.audit_entity: line for line in audit.audit_lines}
    assert by_entity["result"].audit_missing == 2
    assert by_entity["incident"].audit_extra == 2
    assert by_entity["fixture"].audit_status == "complete"
    exact = archive_completeness([RolloverCount("team", 4)], [RolloverCount("team", 4)])
    assert exact.audit_complete is True
    assert exact.audit_completeness_bp == 10000


def test_next_season_seeding_exact_movements() -> None:
    from seasonline.season_rollover import FinalTableLine, next_season_seeding

    finals = [FinalTableLine(f"T{tier}-{pos}", f"Div{tier}", tier, pos, 50 - pos)
              for tier in (1, 2) for pos in range(1, 7)]
    seeds = next_season_seeding(finals, promotion_places=2, relegation_places=2, tier_count=2)
    by_team = {next_line.seed_team: next_line for next_line in seeds}
    assert by_team["T2-1"].seed_movement == "promoted"
    assert by_team["T2-1"].seed_to_tier == 1
    assert by_team["T1-6"].seed_movement == "relegated"
    assert by_team["T1-6"].seed_to_tier == 2
    assert by_team["T1-1"].seed_movement == "stayed"
    assert by_team["T2-6"].seed_movement == "stayed"  # bottom tier
    tier_one = [next_line for next_line in seeds if next_line.seed_to_tier == 1]
    assert [next_line.seed_number for next_line in tier_one] == [1, 2, 3, 4, 5, 6]
    assert tier_one[0].seed_team == "T1-1"
    seeding_cases = [("seeding_finals_empty", lambda: next_season_seeding([])),
        ("seeding_positions_gap", lambda: next_season_seeding(
            [FinalTableLine("A", "D1", 1, 2, 10)])),]
    assert_refusals(tuple(seeding_cases), InputError)


def test_rollover_and_seeding_verbs_over_stored_rows(repo, setup) -> None:
    from seasonline.season_rollover_adapters import (
        season_rollover,
        season_seeding,
    )
    from tests.factories import make_fixture, record_result

    rollover_fixture = make_fixture(repo, setup)
    record_result(repo, rollover_fixture, 2, 0)
    season_rollover_season_id = int(setup["season"]["id"])
    rollover_plan = season_rollover(repo, season_rollover_season_id, as_of="2027-06-01")
    assert rollover_plan["ready"] is True
    assert rollover_plan["archive_rows"] >= 2
    seeding = season_seeding(repo, season_rollover_season_id, as_of="2027-06-01")
    assert seeding["seeds"][0]["team"] == "Alpha"
    assert seeding["seeds"][0]["movement"] == "stayed"


def test_archive_audit_complete_and_tampered(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_audit
    from tests.factories import AT

    season_rollover_season_id = int(setup["season"]["id"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_rollover_season_id, archive, exported_at=AT)
    archive_audit = season_archive_audit(repo, season_rollover_season_id, archive)
    assert archive_audit["complete"] is True
    assert archive_audit["completeness_basis_points"] == 10000
    assert archive_audit["problem_entities"] == []
    assert archive_audit["expected_rows"] == archive_audit["archived_rows"] > 0
    archive_bundle = json.loads(archive.read_text(encoding="utf-8"))
    archive_bundle["tables"]["team"].pop()
    archive_bundle["tables"]["league"].append(dict(archive_bundle["tables"]["league"][0], id=9999))
    archive.write_text(json.dumps(archive_bundle), encoding="utf-8")
    tampered = season_archive_audit(repo, season_rollover_season_id, archive)
    assert tampered["complete"] is False
    assert tampered["problem_entities"] == ["league", "team"]
    by_entity = {archive_row["entity"]: archive_row for archive_row in tampered["entities"]}
    assert by_entity["team"]["missing"] == 1
    assert by_entity["team"]["status"] == "missing_rows"
    assert by_entity["league"]["extra"] == 1
    assert tampered["completeness_basis_points"] < 10000


def test_archive_audit_cli_exit_codes(repo, setup, tmp_path, capsys) -> None:
    from seasonline import season_bundle
    from tests.factories import AT, cli_run

    season_rollover_season_id = int(setup["season"]["id"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_rollover_season_id, archive, exported_at=AT)
    # CLI needs a file database; the in-memory repo cannot be reopened,
    # so judge the missing-bundle refusal through the demo database.
    assert cli_run(str(tmp_path / "none.db"), "season", "archive-audit",
                   "--season-id", "1", "--path", str(archive), role="supervisor") == 1
    capsys.readouterr()


def test_handover_readiness_composes_legs(repo, setup, tmp_path) -> None:
    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import (
        season_handover_readiness,
    )
    from tests.factories import AT, make_fixture, record_result

    handover_fixture = make_fixture(repo, setup)
    record_result(repo, handover_fixture, 2, 0)
    season_rollover_season_id = int(setup["season"]["id"])
    early = season_handover_readiness(repo, season_rollover_season_id, as_of="2027-05-01")
    assert early["ready"] is False
    assert early["archive_judged"] is False
    assert early["archive_complete"] is None
    assert any(blocker.startswith("rollover:season_not_ended")
               for blocker in early["blockers"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_rollover_season_id, archive, exported_at=AT)
    ready = season_handover_readiness(repo, season_rollover_season_id, as_of="2027-06-01",
        path=str(archive))
    assert ready["ready"] is True
    assert ready["blockers"] == []
    assert ready["archive_complete"] is True
    assert ready["seeds"] == 2


def test_archive_compare_names_closer(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_compare
    from tests.factories import AT

    season_rollover_season_id = int(setup["season"]["id"])
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    season_bundle.write_season_bundle(repo, season_rollover_season_id, left, exported_at=AT)
    archive_bundle = json.loads(left.read_text(encoding="utf-8"))
    archive_bundle["tables"]["team"].pop()
    right.write_text(json.dumps(archive_bundle), encoding="utf-8")
    board = season_archive_compare(repo, season_rollover_season_id, left=str(left),
        right=str(right))
    assert board["closer"] == "left"
    assert board["left_complete"] is True
    assert board["right_complete"] is False
    assert board["completeness_delta_basis_points"] < 0
    assert board["entity_deltas"] == [{"entity": "team", "expected": 2, "left": 2, "right": 1,
         "delta": -1}]
    same = season_archive_compare(repo, season_rollover_season_id, left=str(left), right=str(left))
    assert same["closer"] == "identical"
    assert same["entity_deltas"] == []


def test_archive_audit_scope_mismatch_fails_complete(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_audit
    from tests.factories import AT

    scope_season = int(setup["season"]["id"])
    scope_archive = tmp_path / "scope.json"
    season_bundle.write_season_bundle(repo, scope_season, scope_archive, exported_at=AT)
    scope_bundle = json.loads(scope_archive.read_text(encoding="utf-8"))
    scope_bundle["scope"]["season_id"] = scope_season + 41
    scope_archive.write_text(json.dumps(scope_bundle), encoding="utf-8")
    scope_audit = season_archive_audit(repo, scope_season, scope_archive)
    assert scope_audit["claimed_season_id"] == scope_season + 41
    assert scope_audit["scope_matches"] is False
    assert scope_audit["complete"] is False
    assert scope_audit["problem_entities"] == []
    assert scope_audit["completeness_basis_points"] == 10000
    assert scope_audit["expected_rows"] == scope_audit["archived_rows"]
    assert scope_audit["path"] == str(scope_archive)
    assert len(str(scope_audit["digest"])) >= 16


def test_archive_compare_tied_when_gaps_differ(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_compare
    from tests.factories import AT

    tied_season = int(setup["season"]["id"])
    tied_source = tmp_path / "tied-source.json"
    season_bundle.write_season_bundle(repo, tied_season, tied_source, exported_at=AT)
    tied_bundle = json.loads(tied_source.read_text(encoding="utf-8"))
    team_gap = json.loads(json.dumps(tied_bundle))
    team_gap["tables"]["team"].pop()
    team_gap_path = tmp_path / "team-gap.json"
    team_gap_path.write_text(json.dumps(team_gap), encoding="utf-8")
    division_gap = json.loads(json.dumps(tied_bundle))
    division_gap["tables"]["division"].pop()
    division_gap_path = tmp_path / "division-gap.json"
    division_gap_path.write_text(json.dumps(division_gap), encoding="utf-8")
    tied_board = season_archive_compare(repo, tied_season, left=str(team_gap_path),
        right=str(division_gap_path))
    assert tied_board["closer"] == "tied"
    assert tied_board["completeness_delta_basis_points"] == 0
    assert tied_board["left_complete"] is False
    assert tied_board["right_complete"] is False
    assert tied_board["left_problem_entities"] == ["team"]
    assert tied_board["right_problem_entities"] == ["division"]
    tied_deltas = {row["entity"]: row for row in tied_board["entity_deltas"]}
    assert tied_deltas["team"]["delta"] == 1
    assert tied_deltas["division"]["delta"] == -1
    assert tied_deltas["team"]["expected"] == 2
    assert tied_deltas["division"]["expected"] == 1


def test_handover_tampered_archive_blocks_ready(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import (
        season_handover_readiness,
    )
    from tests.factories import AT, make_fixture, record_result

    handover_fixture = make_fixture(repo, setup)
    record_result(repo, handover_fixture, 3, 1)
    handover_season = int(setup["season"]["id"])
    handover_archive = tmp_path / "handover.json"
    season_bundle.write_season_bundle(repo, handover_season, handover_archive, exported_at=AT)
    handover_bundle = json.loads(handover_archive.read_text(encoding="utf-8"))
    handover_bundle["tables"]["fixture"].pop()
    handover_archive.write_text(json.dumps(handover_bundle), encoding="utf-8")
    blocked_handover = season_handover_readiness(repo, handover_season, as_of="2027-06-01",
        path=str(handover_archive))
    assert blocked_handover["ready"] is False
    assert blocked_handover["rollover_ready"] is True
    assert blocked_handover["archive_judged"] is True
    assert blocked_handover["archive_complete"] is False
    assert blocked_handover["blockers"] == ["archive_incomplete:fixture"]
    assert blocked_handover["seeds"] == 2
    assert blocked_handover["archive_completeness_basis_points"] < 10000
    unjudged_handover = season_handover_readiness(repo, handover_season, as_of="2027-06-01")
    assert unjudged_handover["archive_judged"] is False
    assert unjudged_handover["archive_complete"] is None
    assert unjudged_handover["archive_completeness_basis_points"] is None
    assert unjudged_handover["ready"] is True
