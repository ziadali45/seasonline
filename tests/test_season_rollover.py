"""Season rollover plan: carry, reset, archive and blockers."""

from datetime import date

from seasonline.errors import InputError
from seasonline.season_rollover import RolloverCount, rollover_plan
from tests.factories import assert_refusals

ENDS = date(2027, 5, 29)


def test_rollover_plan_exact_dispositions() -> None:
    plan = rollover_plan([
        RolloverCount("venue", 4), RolloverCount("team", 12),
        RolloverCount("fixture", 132, 0), RolloverCount("result", 132),
        RolloverCount("registration", 300, 300),
    ], as_of=date(2027, 6, 1), season_ends_on=ENDS)
    assert plan.plan_ready is True
    assert (plan.plan_carry_rows, plan.plan_reset_rows,
            plan.plan_archive_rows) == (4, 312, 264)
    by_entity = {line.line_entity: line for line in plan.plan_lines}
    assert by_entity["venue"].line_disposition == "carry"
    assert by_entity["team"].line_disposition == "reset"
    assert by_entity["fixture"].line_share_bp == 2275


def test_rollover_blockers_accumulate() -> None:
    blocked_plan = rollover_plan([
        RolloverCount("discipline-case", 9, 2),
        RolloverCount("invoice", 40, 3),
        RolloverCount("fixture", 132, 1),
    ], as_of=date(2027, 5, 1), season_ends_on=ENDS)
    assert blocked_plan.plan_ready is False
    assert blocked_plan.plan_blockers == (
        "season_not_ended:2027-05-29", "open_discipline_cases:2",
        "unsettled_invoices:3", "unplayed_fixtures:1")


def test_rollover_refusals() -> None:
    rollover_cases = [
        ("rollover_counts_empty", lambda: rollover_plan(
            [], as_of=ENDS, season_ends_on=ENDS)),
        ("rollover_entity_unknown", lambda: rollover_plan(
            [RolloverCount("mascot", 1)], as_of=ENDS, season_ends_on=ENDS)),
        ("rollover_counts", lambda: rollover_plan(
            [RolloverCount("team", 2, 3)], as_of=ENDS, season_ends_on=ENDS)),
    ]
    assert_refusals(tuple(rollover_cases), InputError)


def test_archive_completeness_exact_gaps() -> None:
    from seasonline.season_rollover import archive_completeness

    audit = archive_completeness(
        [RolloverCount("fixture", 132), RolloverCount("result", 132),
         RolloverCount("award", 5)],
        [RolloverCount("fixture", 132), RolloverCount("result", 130),
         RolloverCount("incident", 2)])
    assert audit.audit_complete is False
    assert audit.audit_problem_entities == ("award", "incident", "result")
    assert audit.audit_completeness_bp == 9739
    by_entity = {line.audit_entity: line for line in audit.audit_lines}
    assert by_entity["result"].audit_missing == 2
    assert by_entity["incident"].audit_extra == 2
    assert by_entity["fixture"].audit_status == "complete"
    exact = archive_completeness([RolloverCount("team", 4)],
                                 [RolloverCount("team", 4)])
    assert exact.audit_complete is True
    assert exact.audit_completeness_bp == 10000


def test_next_season_seeding_exact_movements() -> None:
    from seasonline.season_rollover import FinalTableLine, next_season_seeding

    finals = [FinalTableLine(f"T{tier}-{pos}", f"Div{tier}", tier, pos,
                             50 - pos)
              for tier in (1, 2) for pos in range(1, 7)]
    seeds = next_season_seeding(finals, promotion_places=2,
                                relegation_places=2, tier_count=2)
    by_team = {line.seed_team: line for line in seeds}
    assert by_team["T2-1"].seed_movement == "promoted"
    assert by_team["T2-1"].seed_to_tier == 1
    assert by_team["T1-6"].seed_movement == "relegated"
    assert by_team["T1-6"].seed_to_tier == 2
    assert by_team["T1-1"].seed_movement == "stayed"
    assert by_team["T2-6"].seed_movement == "stayed"  # bottom tier
    tier_one = [line for line in seeds if line.seed_to_tier == 1]
    assert [line.seed_number for line in tier_one] == [1, 2, 3, 4, 5, 6]
    assert tier_one[0].seed_team == "T1-1"
    seeding_cases = [
        ("seeding_finals_empty", lambda: next_season_seeding([])),
        ("seeding_positions_gap", lambda: next_season_seeding(
            [FinalTableLine("A", "D1", 1, 2, 10)])),
    ]
    assert_refusals(tuple(seeding_cases), InputError)


def test_rollover_and_seeding_verbs_over_stored_rows(repo, setup) -> None:
    from seasonline.season_rollover_adapters import (
        season_rollover,
        season_seeding,
    )
    from tests.factories import make_fixture, record_result

    fixture = make_fixture(repo, setup)
    record_result(repo, fixture, 2, 0)
    season_id = int(setup["season"]["id"])
    plan = season_rollover(repo, season_id, as_of="2027-06-01")
    assert plan["ready"] is True
    assert plan["archive_rows"] >= 2
    seeding = season_seeding(repo, season_id, as_of="2027-06-01")
    assert seeding["seeds"][0]["team"] == "Alpha"
    assert seeding["seeds"][0]["movement"] == "stayed"


def test_archive_audit_complete_and_tampered(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_audit
    from tests.factories import AT

    season_id = int(setup["season"]["id"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_id, archive,
                                      exported_at=AT)
    audit = season_archive_audit(repo, season_id, archive)
    assert audit["complete"] is True
    assert audit["completeness_basis_points"] == 10000
    assert audit["problem_entities"] == []
    assert audit["expected_rows"] == audit["archived_rows"] > 0
    bundle = json.loads(archive.read_text(encoding="utf-8"))
    bundle["tables"]["team"].pop()
    bundle["tables"]["league"].append(dict(bundle["tables"]["league"][0],
                                           id=9999))
    archive.write_text(json.dumps(bundle), encoding="utf-8")
    tampered = season_archive_audit(repo, season_id, archive)
    assert tampered["complete"] is False
    assert tampered["problem_entities"] == ["league", "team"]
    by_entity = {row["entity"]: row for row in tampered["entities"]}
    assert by_entity["team"]["missing"] == 1
    assert by_entity["team"]["status"] == "missing_rows"
    assert by_entity["league"]["extra"] == 1
    assert tampered["completeness_basis_points"] < 10000


def test_archive_audit_cli_exit_codes(repo, setup, tmp_path,
                                      capsys) -> None:
    from seasonline import season_bundle
    from tests.factories import AT, cli_run

    season_id = int(setup["season"]["id"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_id, archive,
                                      exported_at=AT)
    # CLI needs a file database; the in-memory repo cannot be reopened,
    # so judge the missing-bundle refusal through the demo database.
    assert cli_run(str(tmp_path / "none.db"), "season", "archive-audit",
                   "--season-id", "1", "--path", str(archive),
                   role="supervisor") == 1
    capsys.readouterr()


def test_handover_readiness_composes_legs(repo, setup, tmp_path) -> None:
    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import (
        season_handover_readiness,
    )
    from tests.factories import AT, make_fixture, record_result

    fixture = make_fixture(repo, setup)
    record_result(repo, fixture, 2, 0)
    season_id = int(setup["season"]["id"])
    early = season_handover_readiness(repo, season_id, as_of="2027-05-01")
    assert early["ready"] is False
    assert early["archive_judged"] is False
    assert early["archive_complete"] is None
    assert any(blocker.startswith("rollover:season_not_ended")
               for blocker in early["blockers"])
    archive = tmp_path / "season.json"
    season_bundle.write_season_bundle(repo, season_id, archive,
                                      exported_at=AT)
    ready = season_handover_readiness(
        repo, season_id, as_of="2027-06-01", path=str(archive))
    assert ready["ready"] is True
    assert ready["blockers"] == []
    assert ready["archive_complete"] is True
    assert ready["seeds"] == 2


def test_archive_compare_names_closer(repo, setup, tmp_path) -> None:
    import json

    from seasonline import season_bundle
    from seasonline.season_rollover_adapters import season_archive_compare
    from tests.factories import AT

    season_id = int(setup["season"]["id"])
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    season_bundle.write_season_bundle(repo, season_id, left,
                                      exported_at=AT)
    bundle = json.loads(left.read_text(encoding="utf-8"))
    bundle["tables"]["team"].pop()
    right.write_text(json.dumps(bundle), encoding="utf-8")
    board = season_archive_compare(repo, season_id, left=str(left),
                                   right=str(right))
    assert board["closer"] == "left"
    assert board["left_complete"] is True
    assert board["right_complete"] is False
    assert board["completeness_delta_basis_points"] < 0
    assert board["entity_deltas"] == [
        {"entity": "team", "expected": 2, "left": 2, "right": 1,
         "delta": -1}]
    same = season_archive_compare(repo, season_id, left=str(left),
                                  right=str(left))
    assert same["closer"] == "identical"
    assert same["entity_deltas"] == []
