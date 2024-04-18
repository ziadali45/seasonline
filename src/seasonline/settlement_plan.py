"""Arrears settlement plan for one party, read from live invoices.

The pure engine judges the plan; this adapter gathers the party's
overdue open invoices in one bound query (late-fee lines capped at
each balance), refuses a settled party through the verdict blockers,
and renders instalments with the invoice slices each one reaches.
Nothing is written: recording payments against the plan stays with
the payment verbs, so a plan can be re-cut freely as balances move.
"""

from __future__ import annotations

from seasonline.fees_settlement import ArrearsItem, plan_settlement
from seasonline.fees_waterfall import open_party_invoices, resolve_party
from seasonline.repository import Repository
from seasonline.timeutil import as_of_date


def arrears_settlement_plan(repo: Repository, *, count: int, first_due: str,
                            as_of: str, cadence: str = "monthly",
                            team_id: int | None = None,
                            player_id: int | None = None) -> dict[str, object]:
    """Dated instalments clearing one party's overdue open balances."""
    plan_day = as_of_date(as_of)
    column, party_id, party = resolve_party(
        repo, team_id, player_id, "settlement_party")
    rows = open_party_invoices(repo, column, party_id,
                               overdue_before=plan_day.isoformat())
    items = tuple(ArrearsItem(
        int(row["id"]), str(row["due_on"]), int(row["balance_cents"]),
        min(int(row["balance_cents"]),
            max(0, int(row["late_fee_cents"] or 0)))) for row in rows)
    verdict = plan_settlement(items, count=count, first_due=first_due,
                              cadence=cadence, as_of=plan_day.isoformat())
    verdict.require_ok("settlement_blocked")
    slices_by_number: dict[int, list[dict[str, object]]] = {}
    for slice_row in verdict.slices:
        slices_by_number.setdefault(slice_row.instalment_number, []).append(
            {"invoice_id": slice_row.invoice_id, "kind": slice_row.kind,
             "amount_cents": slice_row.amount_cents})
    return {"party_column": column, "party_id": party_id,
        "party": party.get("name") or party.get("full_name"),
        "as_of": plan_day.isoformat(), "cadence": cadence,
        "total_cents": verdict.total_cents,
        "invoices": [{"invoice_id": item.invoice_id, "due_on": item.due_on,
                      "balance_cents": item.balance_cents,
                      "late_fee_cents": item.late_fee_cents}
                     for item in items],
        "instalments": [
            {"number": instalment.instalment_number,
             "due_on": instalment.due_date.isoformat(),
             "amount_cents": instalment.amount_cents,
             "slices": slices_by_number.get(instalment.instalment_number, [])}
            for instalment in verdict.instalments],
        "next_due_on": verdict.instalments[0].due_date.isoformat(),
        "catch_up_cents": verdict.instalments[0].amount_cents,
        "blockers": list(verdict.blockers)}
