import datetime as _dtm

import pytest as _pytest

from seasonline import matchday_planning as _mp
from seasonline.errors import InputError as _MatchdayError
from tests.factories import refusal_batch, refused

KICKOFF_AT = _dtm.datetime(2027, 3, 6, 15, 0)
REPORTED_AT = _dtm.datetime(2027, 3, 6, 16, 20)
AS_OF = _dtm.date(2027, 3, 6)
ALL_DONE = ("venue", "officials", "squads", "clearances", "kit", "communications")


@_pytest.mark.parametrize("flags,minutes_before,expected_report", [
    ((True, True, True, True, True, True), 180, ("ready", 100, (), ALL_DONE)),
    ((False, False, False, False, False, False), 180,
     ("blocked", 0, (("venue", "critical", 25), ("officials", "critical", 25),
                     ("clearances", "critical", 15), ("squads", "major", 20),
                     ("kit", "minor", 10), ("communications", "minor", 5)), ())),
    ((True, True, True, True, False, False), 180,
     ("conditional", 85, (("kit", "minor", 10), ("communications", "minor", 5)),  # at 180m
      ("venue", "officials", "squads", "clearances"))),  # core four done, 180
    ((True, True, True, True, False, False), 121,
     ("conditional", 85, (("kit", "minor", 10), ("communications", "minor", 5)),  # at 121m
      ("venue", "officials", "squads", "clearances"))),  # core four done, 121
    ((True, True, True, True, False, False), 120,
     ("blocked", 85, (("communications", "major", 5), ("kit", "minor", 10)),  # at 120m
      ("venue", "officials", "squads", "clearances"))),  # core four done, 120
    ((True, True, True, True, False, False), 61,
     ("blocked", 85, (("communications", "major", 5), ("kit", "minor", 10)),  # at 61m
      ("venue", "officials", "squads", "clearances"))),  # core four done, 61
    ((True, True, True, True, False, False), 60,
     ("blocked", 85, (("kit", "major", 10), ("communications", "major", 5)),
      ("venue", "officials", "squads", "clearances"))),  # core four done, 60
    ((True, True, False, True, True, True), 30,
     ("blocked", 80, (("squads", "major", 20),),
      ("venue", "officials", "clearances", "kit", "communications"))),
    ((True, True, True, False, True, True), 240,
     ("blocked", 85, (("clearances", "critical", 15),),
      ("venue", "officials", "squads", "kit", "communications"))),
    ((False, True, True, True, True, False), 90,
     ("blocked", 70, (("venue", "critical", 25), ("communications", "major", 5)),
      ("officials", "squads", "clearances", "kit"))),])
def test_readiness_checklist_scoring(flags, minutes_before, expected_report):
    assessed = KICKOFF_AT - _dtm.timedelta(minutes=minutes_before)
    report = _mp.readiness_checklist(_mp.ReadinessFacts(*flags), KICKOFF_AT, assessed)
    assert (report.verdict, report.score, report.blockers,
            report.completed) == expected_report
    assert report.minutes_to_kickoff == minutes_before


def test_readiness_assessment_after_kickoff_refused():
    with refused("assessment_after_kickoff", _MatchdayError):
        _mp.readiness_checklist(_mp.ReadinessFacts(True, True, True, True, True, True),
                            KICKOFF_AT, KICKOFF_AT + _dtm.timedelta(minutes=1))


def test_expiry_forecast_buckets_and_boundaries():
    items = (_mp.ExpiryItem(8, "clearance", _dtm.date(2027, 6, 5)),
             _mp.ExpiryItem(1, "document", _dtm.date(2027, 3, 5)),
             _mp.ExpiryItem(3, "document", _dtm.date(2027, 3, 13)),
             _mp.ExpiryItem(2, "clearance", _dtm.date(2027, 3, 6)),
             _mp.ExpiryItem(5, "document", _dtm.date(2027, 4, 5)),
             _mp.ExpiryItem(4, "clearance", _dtm.date(2027, 3, 14)),
             _mp.ExpiryItem(7, "document", _dtm.date(2027, 6, 4)),
             _mp.ExpiryItem(6, "clearance", _dtm.date(2027, 4, 6)))
    buckets = _mp.expiry_forecast(items, AS_OF)
    assert tuple((b.label, b.horizon_days, b.subject_ids) for b in buckets) == (
        ("expired", None, (1,)), ("due_within_7_days", 7, (2, 3)),
        ("due_within_30_days", 30, (4, 5)), ("due_within_90_days", 90, (6, 7)),
        ("later", None, (8,)))


def test_expiry_forecast_custom_horizons_and_empty():
    soon = (_mp.ExpiryItem(11, "document", _dtm.date(2027, 3, 7)),
            _mp.ExpiryItem(12, "clearance", _dtm.date(2027, 3, 8)))
    custom = _mp.expiry_forecast(soon, AS_OF, horizons=(1,))
    assert tuple((b.label, b.subject_ids) for b in custom) == (
        ("expired", ()), ("due_within_1_days", (11,)), ("later", (12,)))
    empty_buckets = _mp.expiry_forecast((), AS_OF, horizons=())
    assert tuple((b.label, b.subject_ids) for b in empty_buckets) == (
        ("expired", ()), ("later", ()))


def test_expiry_same_day_ordering_and_shared_subject_id():
    shared = (_mp.ExpiryItem(9, "document", _dtm.date(2027, 3, 10)),
              _mp.ExpiryItem(9, "clearance", _dtm.date(2027, 3, 10)),
              _mp.ExpiryItem(3, "clearance", _dtm.date(2027, 3, 10)))
    first_bucket = _mp.expiry_forecast(shared, AS_OF)[1]
    assert first_bucket.subject_ids == (3, 9, 9)


@_pytest.mark.parametrize("severity,safeguarding,stopped,expected_triage", [
    ("low", False, False, ("low", 1440, 10080, "duty_officer")),
    ("medium", False, False, ("medium", 240, 2880, "league_manager")),
    ("high", False, False, ("high", 60, 720, "operations_lead")),
    ("critical", False, False, ("critical", 15, 240, "league_director")),
    ("low", True, False, ("high", 60, 720, "operations_lead")),
    ("low", True, True, ("critical", 15, 240, "league_director")),
    ("medium", False, True, ("high", 60, 720, "operations_lead")),
    ("medium", True, False, ("high", 60, 720, "operations_lead")),
    ("high", False, True, ("critical", 15, 240, "league_director")),
    ("critical", True, True, ("critical", 15, 240, "league_director")),])
def test_incident_triage_matrix(severity, safeguarding, stopped, expected_triage):
    triage = _mp.triage_incident(severity, REPORTED_AT, safeguarding=safeguarding,
                             match_stopped=stopped)
    effective, ack_mins, resolve_mins, owner = expected_triage
    assert (triage.severity, triage.escalate_to) == (effective, owner)
    assert triage.acknowledge_by == REPORTED_AT + _dtm.timedelta(minutes=ack_mins)
    assert triage.resolve_by == REPORTED_AT + _dtm.timedelta(minutes=resolve_mins)


def test_critical_path_diamond_with_slack():
    tasks = (_mp.PlanTask("D", 10, ("B", "C")), _mp.PlanTask("C", 50, ("A",)),
             _mp.PlanTask("A", 30), _mp.PlanTask("B", 20, ("A",)))
    start = _dtm.datetime(2027, 3, 6, 9, 0)
    plan = _mp.critical_path(tasks, start)
    assert (plan.duration_minutes, plan.project_finish) == (90, _dtm.datetime(2027, 3, 6, 10, 30))
    assert plan.critical_task_ids == ("A", "C", "D")
    assert plan.slack_minutes == (("A", 0), ("B", 30), ("C", 0), ("D", 0))
    assert plan.earliest_finish == (("A", _dtm.datetime(2027, 3, 6, 9, 30)),
                                    ("B", _dtm.datetime(2027, 3, 6, 9, 50)),
                                    ("C", _dtm.datetime(2027, 3, 6, 10, 20)),
                                    ("D", _dtm.datetime(2027, 3, 6, 10, 30)))


@_pytest.mark.parametrize("task_rows,expected_minutes,expected_critical,expected_slack", [
    ((("X", 10, ()), ("Y", 40, ())), 40, ("Y",), (("X", 30), ("Y", 0))),
    ((("A", 10, ()), ("B", 20, ("A",)), ("C", 20, ("A",)), ("D", 5, ("B", "C"))),
     35, ("A", "B", "C", "D"), (("A", 0), ("B", 0), ("C", 0), ("D", 0))),
    ((("only", 45, ()),), 45, ("only",), (("only", 0),)),
    ((("setup", 15, ()), ("inspect", 15, ("setup",)), ("open", 5, ("inspect",))),
     35, ("setup", "inspect", "open"), (("inspect", 0), ("open", 0), ("setup", 0))),])
def test_critical_path_shapes(task_rows, expected_minutes, expected_critical, expected_slack):
    plan_tasks = tuple(_mp.PlanTask(tid, mins, deps) for tid, mins, deps in task_rows)
    shaped = _mp.critical_path(plan_tasks, _dtm.datetime(2027, 3, 6, 8, 0))
    assert shaped.duration_minutes == expected_minutes
    assert shaped.critical_task_ids == expected_critical
    assert shaped.slack_minutes == expected_slack


def test_matchday_planning_refusal_codes() -> None:
    with refusal_batch("matchday_planning_refusal_codes") as case:
        case('unknown_expiry_kind',
             lambda: _mp.expiry_forecast((_mp.ExpiryItem(1, 'passport', AS_OF),), AS_OF))
        case('invalid_expiry_item',
             lambda: _mp.expiry_forecast((_mp.ExpiryItem(0, 'document', AS_OF),), AS_OF))
        case('duplicate_expiry_item',
             lambda: _mp.expiry_forecast(
                 (_mp.ExpiryItem(1, 'document', AS_OF), _mp.ExpiryItem(1, 'document', AS_OF)),
                 AS_OF,
             ))
        case('invalid_horizons', lambda: _mp.expiry_forecast((), AS_OF, horizons=(30, 7)))
        case('invalid_horizons', lambda: _mp.expiry_forecast((), AS_OF, horizons=(7, 7)))
        case('invalid_horizons', lambda: _mp.expiry_forecast((), AS_OF, horizons=(0,)))
        case('invalid_horizons', lambda: _mp.expiry_forecast((), AS_OF, horizons=(-1,)))
        case('unknown_severity', lambda: _mp.triage_incident('severe', REPORTED_AT))
        case('empty_task_plan', lambda: _mp.critical_path((), REPORTED_AT))
        case('duplicate_task',
             lambda: _mp.critical_path(
                 (_mp.PlanTask('A', 5), _mp.PlanTask('A', 5)),
                 REPORTED_AT,
             ))
        case('invalid_task', lambda: _mp.critical_path((_mp.PlanTask(' ', 5),), REPORTED_AT))
        case('invalid_task_duration',
             lambda: _mp.critical_path((_mp.PlanTask('A', 0),), REPORTED_AT))
        case('invalid_task_duration',
             lambda: _mp.critical_path((_mp.PlanTask('A', -5),), REPORTED_AT))
        case('unknown_dependency',
             lambda: _mp.critical_path(
                 (_mp.PlanTask('A', 5, ('ghost',)),),
                 REPORTED_AT,
             ))
        case('self_dependency',
             lambda: _mp.critical_path(
                 (_mp.PlanTask('A', 5, ('A',)),),
                 REPORTED_AT,
             ))
        case('duplicate_dependency',
             lambda: _mp.critical_path(
                 (_mp.PlanTask('B', 5, ('A', 'A')), _mp.PlanTask('A', 5)),
                 REPORTED_AT,
             ))
        case('task_cycle',
             lambda: _mp.critical_path(
                 (_mp.PlanTask('A', 5, ('B',)), _mp.PlanTask('B', 5, ('A',))),
                 REPORTED_AT,
             ))
