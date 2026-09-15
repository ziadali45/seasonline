"""Transfer window simulation: budget, wage cap, squad registration.

A window declares opening cash, a weekly wage cap, squad size
limits and homegrown minimums.  Deals are judged in declared order:
a purchase spends fee plus signing costs, a sale brings fee in and
frees wages, a loan moves wages by a declared share.  Every deal
that breaks a rule is refused by name with the window state
unchanged, so a sporting director sees exactly which constraint
binds instead of a plan that quietly overspends.
"""

from __future__ import annotations

from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("Deal", "WindowOutcome", "WindowRules",
           "simulate_window", "window_headroom")


class WindowRules(NamedTuple):
    """Declared constraints for one transfer window."""

    opening_cash_cents: int
    weekly_wage_cap_cents: int
    squad_max: int
    homegrown_min: int
    weeks_remaining: int


class Deal(NamedTuple):
    """One proposed deal; kind is buy, sell, loan_in or loan_out."""

    deal_id: int
    kind: str
    fee_cents: int
    weekly_wage_cents: int
    homegrown: bool = False
    wage_share_bp: int = 10_000


class WindowOutcome(NamedTuple):
    """Accepted deals, refusals with reasons, closing state."""

    accepted: tuple[int, ...]
    refused: tuple[tuple[int, str], ...]
    closing_cash_cents: int
    weekly_wage_cents: int
    squad_size: int
    homegrown: int


_KINDS = ("buy", "sell", "loan_in", "loan_out")


def _validate(rules: WindowRules, deals: tuple[Deal, ...],
              squad_size: int, homegrown: int, weekly_wage: int) -> None:
    if rules.opening_cash_cents < 0 or rules.weekly_wage_cap_cents <= 0:
        raise RefusalError("window_rules", "cash and wage cap are declared")
    if rules.squad_max <= 0 or not 0 <= rules.homegrown_min <= rules.squad_max:
        raise RefusalError("window_squad_rules", "squad limits are inconsistent")
    if rules.weeks_remaining <= 0:
        raise RefusalError("window_weeks", "weeks remaining is positive")
    if squad_size < 0 or homegrown < 0 or homegrown > squad_size:
        raise RefusalError("window_squad_state", "starting squad is inconsistent")
    if weekly_wage < 0 or weekly_wage > rules.weekly_wage_cap_cents:
        raise RefusalError("window_wage_state", "starting wage breaks the cap")
    if len({deal.deal_id for deal in deals}) != len(deals):
        raise RefusalError("window_duplicate_deal", "deal ids repeat")
    for deal in deals:
        if deal.kind not in _KINDS:
            raise RefusalError("window_deal_kind", f"unknown kind {deal.kind!r}")
        if deal.fee_cents < 0 or deal.weekly_wage_cents < 0:
            raise RefusalError("window_deal_amounts", "deal amounts are non-negative")
        if not 0 <= deal.wage_share_bp <= 10_000:
            raise RefusalError("window_wage_share", "wage share outside 0..10000 bp")


def simulate_window(rules: WindowRules, deals: tuple[Deal, ...], *,
                    squad_size: int, homegrown: int,
                    weekly_wage_cents: int) -> WindowOutcome:
    """Judge deals in order against cash, wages and squad rules."""
    _validate(rules, deals, squad_size, homegrown, weekly_wage_cents)
    cash = rules.opening_cash_cents
    wage = weekly_wage_cents
    size, home = squad_size, homegrown
    accepted: list[int] = []
    refused: list[tuple[int, str]] = []
    for deal in deals:
        reason = _deal_refusal(deal, rules, cash, wage, size, home)
        if reason is not None:
            refused.append((deal.deal_id, reason))
            continue
        cash, wage, size, home = _apply(deal, cash, wage, size, home)
        accepted.append(deal.deal_id)
    return WindowOutcome(tuple(accepted), tuple(refused), cash, wage,
                         size, home)


def _wage_delta(deal: Deal) -> int:
    share = deal.weekly_wage_cents * deal.wage_share_bp // 10_000
    if deal.kind in ("buy", "loan_in"):
        return share if deal.kind == "loan_in" else deal.weekly_wage_cents
    return -share if deal.kind == "loan_out" else -deal.weekly_wage_cents


def _deal_refusal(deal: Deal, rules: WindowRules, cash: int, wage: int,
                  size: int, home: int) -> str | None:
    if deal.kind == "buy" and deal.fee_cents > cash:
        return "insufficient_cash"
    if deal.kind == "loan_in" and deal.fee_cents > cash:
        return "insufficient_cash"
    if wage + _wage_delta(deal) > rules.weekly_wage_cap_cents:
        return "wage_cap"
    if deal.kind in ("buy", "loan_in") and size + 1 > rules.squad_max:
        return "squad_full"
    if deal.kind in ("sell", "loan_out"):
        if size - 1 < 0:
            return "squad_empty"
        if deal.homegrown and home - 1 < rules.homegrown_min:
            return "homegrown_minimum"
        if wage + _wage_delta(deal) < 0:
            return "wage_negative"
    return None


def _apply(deal: Deal, cash: int, wage: int, size: int,
           home: int) -> tuple[int, int, int, int]:
    if deal.kind in ("buy", "loan_in"):
        cash -= deal.fee_cents
        size += 1
        home += 1 if deal.homegrown else 0
    else:
        cash += deal.fee_cents
        size -= 1
        home -= 1 if deal.homegrown else 0
    return cash, wage + _wage_delta(deal), size, home


def window_headroom(rules: WindowRules, outcome: WindowOutcome) -> dict[str, int]:
    """Remaining cash, wage room and squad places after a window."""
    return {
        "cash_cents": outcome.closing_cash_cents,
        "wage_room_cents": rules.weekly_wage_cap_cents - outcome.weekly_wage_cents,
        "squad_places": rules.squad_max - outcome.squad_size,
        "homegrown_margin": outcome.homegrown - rules.homegrown_min,
        "wage_commitment_cents": outcome.weekly_wage_cents * rules.weeks_remaining,
    }
