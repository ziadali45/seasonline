"""Allocation waterfall preview for a party's open invoices.

Each open invoice splits into a late-fee component (its late-fee
lines, capped at the balance still owed) and a principal component
for the rest.  The pure waterfall then pays late fees first and
principal oldest-first, so the preview shows exactly where a payment
of a given size would land before it is recorded.
"""

from __future__ import annotations

from seasonline.errors import InputError, require_positive
from seasonline.fees_allocation import Component, allocation_waterfall
from seasonline.repository import Repository
from seasonline.sql_shapes import LATE_FEE_TOTAL, open_invoice_clause
from seasonline.timeutil import parse_date


def payment_waterfall(
    repo: Repository, *, amount_cents: int, team_id: int | None = None,
    player_id: int | None = None) -> dict[str, object]:
    """Preview where ``amount_cents`` lands across open invoices."""
    require_positive(amount_cents, "waterfall_amount",
                     "amount must be positive cents")
    if (team_id is None) == (player_id is None):
        raise InputError("waterfall_party",
                         "name exactly one of team_id or player_id")
    column = "team_id" if team_id is not None else "player_id"
    party_id = team_id if team_id is not None else player_id
    repo.get("team" if team_id is not None else "player", int(party_id or 0))
    waterfall_rows = repo.store.query(
        "SELECT i.id, i.due_on, i.balance_cents," + LATE_FEE_TOTAL +
        f" FROM invoices i WHERE i.{column} = ?"
        " AND " + open_invoice_clause("i") +
        " AND i.balance_cents > 0 ORDER BY i.due_on, i.id", (party_id,))
    components: list[Component] = []
    for row in waterfall_rows:
        balance = int(row["balance_cents"])
        late = min(balance, max(0, int(row["late_fee_cents"] or 0)))
        due = parse_date(str(row["due_on"]))
        if late:
            components.append(Component(
                f"invoice-{row['id']}-late-fee", str(row["id"]),
                "late_fee", due, late))
        if balance - late:
            components.append(Component(
                f"invoice-{row['id']}-principal", str(row["id"]),
                "principal", due, balance - late))
    result = allocation_waterfall(amount_cents, components)
    remaining = dict(result.remaining)
    return {"amount_cents": amount_cents, "party_column": column,
            "party_id": party_id,
            "allocations": [
                {"component_id": component_id, "invoice_id": int(invoice_id),
                 "kind": ("late_fee" if component_id.endswith("late-fee")
                          else "principal"),
                 "amount_cents": cents,
                 "remaining_cents": remaining[component_id]}
                for component_id, invoice_id, cents in result.allocations],
            "unallocated_cents": result.unallocated_cents,
            "open_balance_cents": sum(c.balance_cents for c in components)}
