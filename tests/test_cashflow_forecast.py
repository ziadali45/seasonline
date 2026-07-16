"""Cashflow forecast: declared lines, growth, seasonality, shocks."""

import pytest

from seasonline.cashflow_forecast import CashflowLine, Shock, line_amount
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
