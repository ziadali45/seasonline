"""Cashflow forecast: declared lines, growth, seasonality, shocks."""

import pytest

from seasonline.cashflow_forecast import (
    CashflowLine,
    Shock,
    compare_scenarios,
    forecast,
    forecast_summary,
    line_amount,
    lowest_balance_month,
    recovery_month,
    required_opening,
    runway_months,
)
from seasonline.errors import RefusalError

SEASON = (10_000,) * 6 + (20_000,) + (10_000,) * 5


def test_line_amount_base_growth_and_seasonality() -> None:
    flat = CashflowLine("tickets", "income", 100_000)
    assert line_amount(flat, 0) == 100_000
    assert line_amount(flat, 11) == 100_000
    growing = CashflowLine("sponsors", "income", 100_000, growth_bp=1_000)
    assert line_amount(growing, 1) == 110_000
    assert line_amount(growing, 2) == 121_000
    seasonal = CashflowLine("gate", "income", 50_000, seasonality_bp=SEASON)
    assert line_amount(seasonal, 5) == 50_000
    assert line_amount(seasonal, 6) == 100_000
    assert line_amount(seasonal, 18) == 100_000


def test_line_amount_rounds_half_up_and_dormant_month() -> None:
    line = CashflowLine("shop", "income", 105, growth_bp=1_000)
    assert line_amount(line, 1) == 116  # 115.5 rounds up
    dormant = CashflowLine("tour", "income", 90_000,
                           seasonality_bp=(0,) + (10_000,) * 11)
    assert line_amount(dormant, 0) == 0
    assert line_amount(dormant, 12) == 0
    shrinking = CashflowLine("legacy", "income", 100_000, growth_bp=-5_000)
    assert line_amount(shrinking, 2) == 25_000


@pytest.mark.parametrize("line,code", [
    (CashflowLine(" ", "income", 1), "cashflow_line_name"),
    (CashflowLine("x", "other", 1), "cashflow_line_kind"),
    (CashflowLine("x", "income", -1), "cashflow_line_amount"),
    (CashflowLine("x", "income", 1, growth_bp=10_001), "cashflow_growth"),
    (CashflowLine("x", "income", 1, seasonality_bp=(10_000,) * 11),
     "cashflow_seasonality_length"),
    (CashflowLine("x", "income", 1,
                  seasonality_bp=(30_001,) + (10_000,) * 11),
     "cashflow_seasonality_range"),
])
def test_line_refusals(line: CashflowLine, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        line_amount(line, 0)
    assert caught.value.code == code


def test_negative_month_refused() -> None:
    with pytest.raises(RefusalError) as caught:
        line_amount(CashflowLine("x", "expense", 1), -1)
    assert caught.value.code == "cashflow_month_index"
    assert Shock("cup run", 2, 1, 5_000).delta_cents == 5_000


LINES = (CashflowLine("tickets", "income", 100_000),
         CashflowLine("wages", "expense", 130_000))


def test_forecast_closing_balances_and_shock_window() -> None:
    rows = forecast(50_000, LINES, 3, (Shock("cup", 1, 2, 40_000),))
    assert [row.net_cents for row in rows] == [-30_000, 10_000, 10_000]
    assert [row.closing_cents for row in rows] == [20_000, 30_000, 40_000]
    assert rows[1].shock_cents == 40_000 and rows[0].shock_cents == 0
    assert rows[2].income_cents == 100_000
    assert rows[2].expense_cents == 130_000


def test_summary_lowest_runway_and_negative_months() -> None:
    summary = forecast_summary(50_000, LINES, 4)
    assert summary.closing_cents == -70_000
    assert summary.total_income_cents == 400_000
    assert summary.total_expense_cents == 520_000
    assert summary.total_shock_cents == 0
    assert summary.lowest_month == 3
    assert summary.lowest_balance_cents == -70_000
    assert summary.negative_months == 3
    assert summary.runway_months == 1
    healthy = forecast_summary(500_000, LINES, 4)
    assert healthy.runway_months == 4 and healthy.negative_months == 0


@pytest.mark.parametrize("call,code", [
    (lambda: forecast(0, LINES, 0), "cashflow_horizon"),
    (lambda: forecast(0, (), 3), "cashflow_no_lines"),
    (lambda: forecast(0, LINES + LINES[:1], 3), "cashflow_duplicate_line"),
    (lambda: forecast(0, LINES, 3, (Shock("x", 2, 2, 1),)),
     "cashflow_shock_overrun"),
    (lambda: forecast(0, LINES, 3, (Shock("x", 0, 1, 0),)), "cashflow_shock_delta"),
    (lambda: forecast(0, LINES, 3, (Shock("x", 3, 1, 1),)), "cashflow_shock_start"),
])
def test_forecast_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code


def test_compare_scenarios_against_base() -> None:
    results = compare_scenarios(50_000, LINES, 3, (
        ("cup run", (Shock("cup", 1, 1, 90_000),)),
        ("sponsor loss", (Shock("loss", 0, 3, -20_000),)),
    ))
    assert [row.name for row in results] == ["base", "cup run", "sponsor loss"]
    assert results[0].closing_cents == -40_000
    assert results[0].closing_delta_cents == 0
    assert results[1].closing_cents == 50_000
    assert results[1].closing_delta_cents == 90_000
    assert results[1].runway_months == 3
    assert results[2].closing_delta_cents == -60_000
    assert results[2].lowest_balance_cents == -100_000
    assert results[2].runway_months == 1


def test_required_opening_and_recovery() -> None:
    assert required_opening(LINES, 3) == 90_000
    assert required_opening(LINES, 3, floor_cents=10_000) == 100_000
    surplus = (CashflowLine("tickets", "income", 100_000),)
    assert required_opening(surplus, 2) == -100_000
    rows = forecast(50_000, LINES, 3, (Shock("cup", 2, 1, 90_000),))
    assert recovery_month(50_000, rows) == 2
    assert recovery_month(50_000, forecast(50_000, LINES, 3)) is None
    assert recovery_month(0, forecast(0, surplus, 2)) == 0


@pytest.mark.parametrize("call,code", [
    (lambda: compare_scenarios(
        0, LINES, 3, (("base", ()),)), "cashflow_scenario_name"),
    (lambda: lowest_balance_month(()), "cashflow_no_months"),
    (lambda: runway_months(()),
     "cashflow_no_months"),
])
def test_scenario_refusals(call: object, code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()  # type: ignore[operator]
    assert caught.value.code == code
