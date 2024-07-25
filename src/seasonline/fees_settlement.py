"""Pure arrears settlement planning across a party's open invoices.

A settlement plan answers two questions exactly: what dated
instalments clear the arrears, and which invoice components each
instalment reaches when late fees are cleared before principal,
oldest first.  The instalment split reuses ``instalment_plan`` and
the component order reuses ``allocation_waterfall`` so a plan can
never disagree with the payment preview about where money lands.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from seasonline.errors import collect_blockers, require_input
from seasonline.fees_allocation import (
    Component,
    allocation_waterfall,
    invoice_components,
)
from seasonline.fees_planning import Instalment, instalment_plan
from seasonline.timeutil import as_of_date, parse_date
from seasonline.verdicts import BlockerVerdict


class ArrearsItem(NamedTuple):
    invoice_id: int
    due_on: str
    balance_cents: int
    late_fee_cents: int = 0


class SettlementSlice(NamedTuple):
    instalment_number: int
    invoice_id: int
    kind: str  # settlement slice kind
    amount_cents: int  # settlement slice amount cents


@dataclass(slots=True, frozen=True, eq=True)  # settlement judgement
class SettlementVerdict(BlockerVerdict):
    total_cents: int  # settlement verdict total cents
    instalments: tuple[Instalment, ...]
    slices: tuple[SettlementSlice, ...]


def _components(items: Sequence[ArrearsItem]) -> list[Component]:
    return [component for item in items
            for component in invoice_components(
                item.invoice_id, parse_date(item.due_on, field="due_on"),
                item.balance_cents, item.late_fee_cents)]


def plan_settlement(items: Sequence[ArrearsItem], *, count: int,
                    first_due: str, cadence: str = "monthly",
                    as_of: str) -> SettlementVerdict:
    """Plan instalments clearing ``items``; settlement_blockers name unusable arrears."""
    settlement_day = as_of_date(as_of)
    first = parse_date(first_due, field="first_due")
    ids = [item.invoice_id for item in items]
    require_input(len(set(ids)) == len(ids), "settlement_invoice",
                  "arrears invoice ids must be unique")
    for item in items:
        require_input(item.balance_cents >= 0, "settlement_balance",
                      f"invoice {item.invoice_id} balance must not be negative")
        require_input(0 <= item.late_fee_cents <= item.balance_cents,
                      "settlement_late_fee",
                      f"invoice {item.invoice_id} late fee exceeds its balance")
    total = sum(item.balance_cents for item in items)
    settlement_blockers = collect_blockers((
        (not items, "no_arrears"),
        (total == 0 and bool(items), "arrears_settled"),
        (first < settlement_day,
         f"first_due_before_as_of:{first_due}<{settlement_day.isoformat()}"),))
    if settlement_blockers:
        return SettlementVerdict(total, (), (), blockers=tuple(settlement_blockers))
    instalments = instalment_plan(total, count, first, cadence=cadence)
    ordered = allocation_waterfall(total, _components(items)).allocations
    slices: list[SettlementSlice] = []
    component_index = 0
    component_left = ordered[0][2] if ordered else 0
    for instalment in instalments:
        instalment_left = instalment.amount_cents
        while instalment_left and component_index < len(ordered):
            component_id, invoice_id, _cents = ordered[component_index]
            taken = min(instalment_left, component_left)
            slices.append(SettlementSlice(
                instalment.instalment_number, int(invoice_id),
                "late_fee" if component_id.endswith("late-fee") else "principal",
                taken))
            instalment_left -= taken
            component_left -= taken
            if component_left == 0:
                component_index += 1
                if component_index < len(ordered):
                    component_left = ordered[component_index][2]
    return SettlementVerdict(total, instalments, tuple(slices))
