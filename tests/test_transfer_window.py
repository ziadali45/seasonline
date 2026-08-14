"""Transfer window: cash, wage cap, squad and homegrown rules."""

import pytest

from seasonline.errors import RefusalError
from seasonline.transfer_window import (
    Deal,
    WindowRules,
    simulate_window,
    window_headroom,
)

RULES = WindowRules(10_000_000, 500_000, 25, 8, 20)


def test_buy_sell_and_loan_flow() -> None:
    deals = (
        Deal(1, "buy", 4_000_000, 100_000, homegrown=True),
        Deal(2, "sell", 2_000_000, 50_000),
        Deal(3, "loan_in", 500_000, 80_000, wage_share_bp=5_000),
        Deal(4, "loan_out", 0, 60_000, wage_share_bp=10_000),
    )
    outcome = simulate_window(RULES, deals, squad_size=24, homegrown=8,
                              weekly_wage_cents=400_000)
    assert outcome.accepted == (1, 2, 3, 4)
    assert outcome.closing_cash_cents == 7_500_000
    assert outcome.weekly_wage_cents == 400_000 + 100_000 - 50_000 + 40_000 - 60_000
    assert outcome.squad_size == 24
    assert outcome.homegrown == 9
    headroom = window_headroom(RULES, outcome)
    assert headroom["squad_places"] == 1
    assert headroom["wage_commitment_cents"] == outcome.weekly_wage_cents * 20


def test_refusals_name_the_binding_rule() -> None:
    deals = (
        Deal(1, "buy", 20_000_000, 10_000),
        Deal(2, "buy", 100_000, 200_000),
        Deal(3, "sell", 100_000, 10_000, homegrown=True),
    )
    outcome = simulate_window(RULES, deals, squad_size=25, homegrown=8,
                              weekly_wage_cents=400_000)
    assert outcome.accepted == ()
    assert outcome.refused == ((1, "insufficient_cash"), (2, "wage_cap"),
                               (3, "homegrown_minimum"))
    assert outcome.closing_cash_cents == RULES.opening_cash_cents


def test_squad_full_refusal() -> None:
    outcome = simulate_window(RULES, (Deal(1, "loan_in", 0, 1_000),),
                              squad_size=25, homegrown=10,
                              weekly_wage_cents=100_000)
    assert outcome.refused == ((1, "squad_full"),)


def test_window_refusals() -> None:
    with pytest.raises(RefusalError) as caught:
        simulate_window(RULES, (Deal(1, "swap", 0, 0),), squad_size=20,
                        homegrown=8, weekly_wage_cents=100_000)
    assert caught.value.code == "window_deal_kind"
    with pytest.raises(RefusalError):
        simulate_window(RULES, (), squad_size=20, homegrown=8,
                        weekly_wage_cents=600_000)


def test_more_window_refusals() -> None:
    base = {"squad_size": 20, "homegrown": 8, "weekly_wage_cents": 100_000}
    with pytest.raises(RefusalError):
        simulate_window(WindowRules(-1, 500_000, 25, 8, 20), (), **base)
    with pytest.raises(RefusalError):
        simulate_window(WindowRules(0, 500_000, 0, 8, 20), (), **base)
    with pytest.raises(RefusalError):
        simulate_window(WindowRules(0, 500_000, 25, 8, 0), (), **base)
    with pytest.raises(RefusalError):
        simulate_window(RULES, (), squad_size=5, homegrown=8,
                        weekly_wage_cents=0)
    with pytest.raises(RefusalError):
        simulate_window(RULES, (Deal(1, "buy", 0, 0), Deal(1, "buy", 0, 0)),
                        **base)
    with pytest.raises(RefusalError):
        simulate_window(RULES, (Deal(1, "buy", -1, 0),), **base)
    with pytest.raises(RefusalError):
        simulate_window(RULES, (Deal(1, "loan_in", 0, 0, wage_share_bp=10_001),),
                        **base)
    outcome = simulate_window(RULES, (Deal(1, "sell", 0, 200_000),), **base)
    assert outcome.refused == ((1, "wage_negative"),)
    outcome = simulate_window(RULES, (Deal(1, "sell", 0, 0),),
                              squad_size=0, homegrown=0, weekly_wage_cents=0)
    assert outcome.refused == ((1, "squad_empty"),)
