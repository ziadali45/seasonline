"""Allocation waterfall preview for a party's open invoices.

Each open invoice splits into a late-fee component (its late-fee
lines, capped at the balance still owed) and a principal component
for the rest.  The pure waterfall then pays late fees first and
principal oldest-first, so the preview shows exactly where a payment
of a given size would land before it is recorded.
"""

from __future__ import annotations

from seasonline.errors import InputError, require_positive
from seasonline.fees_allocation import (
    Component,
    allocation_waterfall,
    invoice_components,
)
from seasonline.repository import Repository
from seasonline.sql_shapes import LATE_FEE_TOTAL, open_invoice_clause
from seasonline.store import Row
from seasonline.timeutil import parse_date


def party_column(team_id: int | None, player_id: int | None,
                 code: str) -> tuple[str, int]:
    """Resolve exactly-one party naming to (column, id) or refuse."""
    if (team_id is None) == (player_id is None):
        raise InputError(code, "name exactly one of team_id or player_id")
    if team_id is not None:
        return "team_id", team_id
    return "player_id", int(player_id or 0)


def resolve_party(repo: Repository, team_id: int | None,
                  player_id: int | None,
                  code: str) -> tuple[str, int, Row]:
    """(column, id, row) for exactly one named party, or refuse.

    Waterfall, settlement and refund all name a party the same way;
    resolving the row here keeps the team/player choice and the
    existence check in one spelling.
    """
    column, party_id = party_column(team_id, player_id, code)
    party_row = repo.get("team" if team_id is not None else "player", party_id)
    return column, party_id, party_row


def open_party_invoices(repo: Repository, column: str, party_id: int, *,
                        overdue_before: str | None = None) -> list[Row]:
    """Open positive-balance invoices for a party, oldest due first."""
    overdue = " AND i.due_on < ?" if overdue_before else ""
    params: tuple[object, ...] = ((party_id, overdue_before)
                                  if overdue_before else (party_id,))
    return repo.store.query(
        "SELECT i.id, i.due_on, i.balance_cents, i.description,"
        + LATE_FEE_TOTAL +
        f" FROM invoices i WHERE i.{column} = ?"
        " AND " + open_invoice_clause("i") +
        " AND i.balance_cents > 0" + overdue +
        " ORDER BY i.due_on, i.id", params)


def payment_waterfall(
    repo: Repository, *, amount_cents: int, team_id: int | None = None,
    player_id: int | None = None) -> dict[str, object]:
    """Preview where ``amount_cents`` lands across open invoices."""
    require_positive(amount_cents, "waterfall_amount",
                     "amount must be positive cents")
    column, party_id, _waterfall_party = resolve_party(
        repo, team_id, player_id, "waterfall_party")
    waterfall_rows = open_party_invoices(repo, column, party_id)
    components: list[Component] = []
    for row in waterfall_rows:
        balance = int(row["balance_cents"])
        late = min(balance, max(0, int(row["late_fee_cents"] or 0)))
        components.extend(invoice_components(
            int(row["id"]), parse_date(str(row["due_on"])), balance, late))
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
