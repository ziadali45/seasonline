"""Exact-cent tests for instalment plans, late fees, waivers, forecasts."""

from datetime import date

from seasonline.fees_planning import (
    instalment_plan,
    late_fee,
    team_fee_forecast,
    waiver_application,
)
from tests.factories import refusal_batch

TIERS = [(1, 100), (31, 250), (61, 500)]


def test_monthly_plan_anchors_month_end_and_splits_exactly() -> None:
    test_plan = instalment_plan(10001, 3, date(2026, 1, 31))
    assert [(p.instalment_number, p.due_date, p.amount_cents) for p in test_plan] == [
        (1, date(2026, 1, 31), 3334), (2, date(2026, 2, 28), 3334),
        (3, date(2026, 3, 31), 3333)]
    assert sum(p.amount_cents for p in test_plan) == 10001


def test_monthly_plan_leap_year_february() -> None:
    test_leap = instalment_plan(300, 3, date(2024, 1, 31))
    assert [test_p.due_date for test_p in test_leap] == [date(2024, 1, 31), date(2024, 2, 29),
                                          date(2024, 3, 31)]


def test_first_instalment_uplift_loads_deposit_up_front() -> None:
    test_plan = instalment_plan(10000, 4, date(2026, 1, 31), first_uplift_cents=1000)
    assert [test_p.amount_cents for test_p in test_plan] == [3500, 2167, 2167, 2166]
    assert [test_p.due_date for test_p in test_plan] == [date(2026, 1, 31), date(2026, 2, 28),
                                          date(2026, 3, 31), date(2026, 4, 30)]
    assert sum(test_p.amount_cents for test_p in test_plan) == 10000


def test_weekly_plan_and_single_instalment() -> None:
    test_weekly = instalment_plan(999, 3, date(2026, 2, 27), cadence="weekly")
    assert [(test_p.due_date, test_p.amount_cents) for test_p in test_weekly] == [
        (date(2026, 2, 27), 333), (date(2026, 3, 6), 333), (date(2026, 3, 13), 333)]
    single = instalment_plan(12345, 1, date(2026, 5, 1))
    assert [(test_p.instalment_number, test_p.amount_cents) for test_p in single] == [(1, 12345)]


def test_late_fee_tier_selection_and_boundaries() -> None:
    assert late_fee(20000, 0, tiers=TIERS, flat_fee_cents=500).fee_cents == 0
    test_day30 = late_fee(20000, 30, tiers=TIERS, flat_fee_cents=500)
    assert (test_day30.fee_cents, test_day30.applied_basis_points) == (700, 100)
    day31 = late_fee(20000, 31, tiers=TIERS, flat_fee_cents=500)
    assert (day31.fee_cents, day31.applied_basis_points, day31.capped) == (1000, 250, False)
    test_day61 = late_fee(20000, 61, tiers=TIERS, flat_fee_cents=500)
    assert (test_day61.fee_cents, test_day61.applied_basis_points) == (1500, 500)


def test_late_fee_flat_only_below_first_tier_and_cap() -> None:
    test_flat_only = late_fee(20000, 5, tiers=[(10, 100)], flat_fee_cents=300)
    assert (test_flat_only.fee_cents, test_flat_only.applied_basis_points) == (300, 0)
    capped = late_fee(20000, 90, tiers=TIERS, flat_fee_cents=500, cap_cents=1200)
    assert (capped.fee_cents, capped.capped, capped.flat_fee_cents) == (1200, True, 500)
    test_at_cap = late_fee(20000, 90, tiers=TIERS, flat_fee_cents=500, cap_cents=1500)
    assert (test_at_cap.fee_cents, test_at_cap.capped) == (1500, False)
    test_floored = late_fee(9999, 40, tiers=[(1, 333)])
    assert test_floored.fee_cents == 332


def test_waiver_percentage_floors_exactly() -> None:
    test_result = waiver_application(10001, 2500)
    assert (test_result.waiver_cents, test_result.payable_cents) == (2500, 7501)
    assert (test_result.scholarship_applied_cents, test_result.waiver_capped) == (0, False)
    test_full = waiver_application(7777, 10000)
    assert (test_full.waiver_cents, test_full.payable_cents) == (7777, 0)


def test_waiver_cap_then_scholarship_order() -> None:
    test_result = waiver_application(20000, 5000, cap_cents=6000, scholarship_cents=4000)
    assert (test_result.waiver_cents, test_result.waiver_capped) == (6000, True)
    assert (test_result.scholarship_applied_cents, test_result.payable_cents) == (4000, 10000)
    loose_cap = waiver_application(20000, 1000, cap_cents=9000, scholarship_cents=18000)
    assert (loose_cap.waiver_cents, loose_cap.waiver_capped, loose_cap.payable_cents) == (
        2000, False, 0)


def test_team_forecast_sibling_discounts_and_fixed_fee() -> None:
    forecast = team_fee_forecast(18, 12000, sibling_groups=[2, 3],
                                 sibling_discount_basis_points=2500,
                                 fixed_fee_cents=5000, instalments=4)
    assert forecast.gross_cents == 216000
    assert forecast.sibling_discount_cents == 9000
    assert (forecast.fixed_fee_cents, forecast.forecast_total_cents) == (5000, 212000)
    assert forecast.per_instalment_cents == (53000, 53000, 53000, 53000)


def test_team_forecast_discount_floors_per_player() -> None:
    test_forecast = team_fee_forecast(11, 9999, sibling_groups=[2],
                                 sibling_discount_basis_points=3333, instalments=3)
    assert (test_forecast.gross_cents, test_forecast.sibling_discount_cents) == (109989, 3332)
    assert test_forecast.forecast_total_cents == 106657
    assert test_forecast.per_instalment_cents == (35553, 35552, 35552)
    test_plain = team_fee_forecast(5, 1000)
    assert (test_plain.forecast_total_cents, test_plain.per_instalment_cents) == (5000, (5000,))
    test_free_siblings = team_fee_forecast(3, 4000, sibling_groups=[3],
                                      sibling_discount_basis_points=10000)
    assert (test_free_siblings.sibling_discount_cents, test_free_siblings.forecast_total_cents) == (
        8000, 4000)


def test_fees_planning_refusal_codes() -> None:
    with refusal_batch("fees_planning_refusal_codes") as case:
        case('plan_total', lambda: instalment_plan(0, 3, date(2026, 1, 1)))
        case("plan_count", lambda: instalment_plan(1000, 0, date(2026, 1, 1)))
        case("plan_cadence", lambda: instalment_plan(1000, 3, date(2026, 1, 1), cadence="daily"))
        case("plan_uplift", lambda: instalment_plan(1000, 3, date(2026, 1, 1),
                                                first_uplift_cents=-1))
        case("plan_uplift_too_large", lambda: instalment_plan(1000, 2, date(2026, 1, 1),
                                                          first_uplift_cents=500))
        case("plan_uplift_single", lambda: instalment_plan(1000, 1, date(2026, 1, 1),
                                                       first_uplift_cents=1))
        case("late_principal", lambda: late_fee(-1, 5, tiers=TIERS))
        case("late_days", lambda: late_fee(1000, -1, tiers=TIERS))
        case("late_flat", lambda: late_fee(1000, 5, tiers=TIERS, flat_fee_cents=-1))
        case("late_cap", lambda: late_fee(1000, 5, tiers=TIERS, cap_cents=-1))
        case("late_tiers", lambda: late_fee(1000, 5, tiers=[(31, 100), (1, 50)]))
        case("late_tier_bp", lambda: late_fee(1000, 5, tiers=[(1, 10001)]))
        case("waiver_fee", lambda: waiver_application(-100, 1000))
        case("waiver_bp", lambda: waiver_application(1000, 10001))
        case("waiver_cap", lambda: waiver_application(1000, 1000, cap_cents=-1))
        case("waiver_scholarship", lambda: waiver_application(1000, 0, scholarship_cents=-1))
        case("waiver_over_applied", lambda: waiver_application(1000, 5000, scholarship_cents=501))
        case("forecast_roster", lambda: team_fee_forecast(0, 1000))
        case("forecast_per_player", lambda: team_fee_forecast(5, -1))
        case("forecast_fixed", lambda: team_fee_forecast(5, 1000, fixed_fee_cents=-1))
        case("forecast_discount_bp", lambda: team_fee_forecast(
            5, 1000, sibling_discount_basis_points=10001))
        case("forecast_sibling_group", lambda: team_fee_forecast(5, 1000, sibling_groups=[1]))
        case("forecast_siblings_exceed_roster", lambda: team_fee_forecast(
            3, 1000, sibling_groups=[2, 2]))
        case('forecast_instalments', lambda: team_fee_forecast(5, 1000, instalments=0))
