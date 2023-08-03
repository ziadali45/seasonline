from datetime import date as _date

import pytest as pt

from seasonline import officials_fairness as _of
from seasonline.errors import InputError as _FairnessError


def test_workload_fairness_exact_audit():
    entries = (_of.WorkloadEntry(1, 10, 4, 1000, 5000),
               _of.WorkloadEntry(2, 4, 1, 400, 2000),
               _of.WorkloadEntry(3, 7, 7, 700, 3500))
    audit = _of.workload_fairness(entries)
    assert (audit.officials, audit.total_assignments, audit.mean_assignments_hundredths,
            audit.min_assignments, audit.max_assignments, audit.spread) == (3, 21, 700, 4, 10, 6)
    assert (audit.weekend_assignments, audit.travel_cents, audit.payout_cents) == (12, 2100, 12600)
    assert (audit.busiest_official_id, audit.lightest_official_id,
            audit.overloaded_ids) == (1, 2, (1,))


def test_workload_ties_break_to_smaller_id():
    tied = _of.workload_fairness((_of.WorkloadEntry(5, 8, 2, 0, 0),
                                 _of.WorkloadEntry(2, 8, 3, 0, 0),
                              _of.WorkloadEntry(9, 8, 1, 0, 0)))
    assert (tied.busiest_official_id, tied.lightest_official_id, tied.spread) == (2, 2, 0)
    assert tied.overloaded_ids == ()


@pt.mark.parametrize("loads,expected_overloaded,expected_mean", [
    ((9, 6, 6), (), 700),
    ((10, 6, 5), (1,), 700),
    ((4, 3, 3), (), 333),
    ((12, 12, 1), (1, 2), 833),
    ((0, 0), (), 0),])
def test_workload_overload_threshold_and_mean(loads, expected_overloaded, expected_mean):
    rows = tuple(_of.WorkloadEntry(index + 1, load, 0, 0, 0) for index, load in enumerate(loads))
    fairness = _of.workload_fairness(rows)
    assert fairness.overloaded_ids == expected_overloaded
    assert fairness.mean_assignments_hundredths == expected_mean


def test_monthly_statements_exact_lines():
    records = (_of.FeeRecord(2, _date(2027, 1, 31), 1000, 10),
               _of.FeeRecord(1, _date(2027, 1, 5), 2000, 0),
               _of.FeeRecord(1, _date(2027, 1, 20), 500, 2),
               _of.FeeRecord(1, _date(2027, 2, 1), 700, 4))
    assert _of.monthly_statements(records) == (
        _of.StatementLine(1, "2027-01", 2, 2500, 90, 2590),
        _of.StatementLine(1, "2027-02", 1, 700, 180, 880),
        _of.StatementLine(2, "2027-01", 1, 1000, 450, 1450))


def test_monthly_statements_year_boundary_and_custom_rate():
    crossing = (_of.FeeRecord(7, _date(2027, 1, 1), 100, 10),
                _of.FeeRecord(7, _date(2026, 12, 31), 200, 10))
    lines = _of.monthly_statements(crossing, travel_cents_per_km=100)
    assert tuple(line.month for line in lines) == ("2026-12", "2027-01")
    assert tuple(line.total_cents for line in lines) == (1200, 1100)
    free_travel = _of.monthly_statements(crossing, travel_cents_per_km=0)
    assert tuple(line.travel_cents for line in free_travel) == (0, 0)


def test_monthly_statements_empty_records():
    assert _of.monthly_statements(()) == ()


@pt.mark.parametrize("fairness_call,fairness_code", [
    (lambda: _of.workload_fairness(()), "workload_empty"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, 2, 0, 0, 0),
                                _of.WorkloadEntry(1, 3, 0, 0, 0))), "duplicate_official"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, 2, 3, 0, 0),)), "workload_inconsistent"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, -1, 0, 0, 0),)), "workload_negative"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, 2, -1, 0, 0),)), "workload_negative"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, 2, 0, -5, 0),)), "workload_negative"),
    (lambda: _of.workload_fairness((_of.WorkloadEntry(1, 2, 0, 0, -5),)), "workload_negative"),
    (lambda: _of.monthly_statements((_of.FeeRecord(1, _date(2027, 3, 1), -1, 0),)),
     "invalid_fee_record"),  # negative fee
    (lambda: _of.monthly_statements((_of.FeeRecord(1, _date(2027, 3, 1), 100, -2),)),
     "invalid_fee_record"),  # negative travel
    (lambda: _of.monthly_statements((_of.FeeRecord(0, _date(2027, 3, 1), 100, 2),)),
     "invalid_fee_record"),  # non-positive official
    (lambda: _of.monthly_statements((), travel_cents_per_km=-1), "invalid_travel_rate"),])
def test_officials_fairness_refusal_codes(fairness_call, fairness_code):
    with pt.raises(_FairnessError) as fairness_caught:
        fairness_call()
    assert fairness_caught.value.code == fairness_code
