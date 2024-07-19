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
