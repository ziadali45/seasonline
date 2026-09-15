"""Party refund applied through the refund waterfall, atomically.

Held money is gathered in two bound queries (payments, then their
active allocations), sliced by the pure waterfall, and unwound:
allocated slices shrink or reverse their allocation and re-sync the
invoice, unallocated slices simply leave the held total.  The cash
leg is a ``refunded`` payment row with zero derived cents, matching
the withdrawal refund shape, so held-money totals never double count.
"""

from __future__ import annotations

from seasonline.domain_fees import sync_invoice_status
from seasonline.fees_refund_waterfall import (
    RefundSource,
    RefundVerdict,
    refund_waterfall,
)
from seasonline.fees_waterfall import resolve_party
from seasonline.repository import Repository, atomic, json_ids
from seasonline.store import Row
from seasonline.timeutil import parse_date


def _held_money(repo: Repository, column: str, party_id: int,
                ) -> tuple[list[Row], list[RefundSource]]:
    """Payments plus refund sources for one party, in two bound queries."""
    payments = repo.store.query("SELECT id, received_on, amount_cents, allocated_cents,"
        " unallocated_cents FROM payments"
        f" WHERE {column} = ? AND status IN"
        " ('received','allocated','part-allocated') ORDER BY received_on, id", (party_id,))
    payment_ids = [int(held_row["id"]) for held_row in payments]
    allocations = repo.store.query("SELECT a.id, a.payment_id, a.invoice_id, a.amount_cents,"
        " p.received_on FROM allocations a"
        " JOIN payments p ON p.id = a.payment_id"
        " WHERE a.status = 'active' AND a.payment_id IN"
        " (SELECT value FROM json_each(?)) ORDER BY a.id",
        (json_ids(payment_ids),)) if payment_ids else []
    sources = [RefundSource(f"payment-{held_row['id']}-unallocated", int(held_row["id"]), None,
        "unallocated", int(held_row["unallocated_cents"] or 0),
        str(held_row["received_on"])) for held_row in payments
        if int(held_row["unallocated_cents"] or 0) > 0]
    sources.extend(RefundSource(f"allocation-{held_row['id']}", int(held_row["payment_id"]),
        int(held_row["invoice_id"]), "allocated", int(held_row["amount_cents"]),
        str(held_row["received_on"])) for held_row in allocations)
    return payments, sources


def _slice_rows(verdict: object) -> list[dict[str, object]]:
    slices = getattr(verdict, "slices", ())
    return [{"source_id": s.source_id, "payment_id": s.payment_id,
             "invoice_id": s.invoice_id, "kind": s.kind, "amount_cents": s.amount_cents,
             "remaining_cents": s.remaining_cents} for s in slices]


def _refund_verdict(repo: Repository, amount_cents: int, team_id: int | None, player_id: int | None
                    ) -> tuple[str, int, Row, list[Row], RefundVerdict]:
    """Resolved party, held payments and waterfall verdict for a refund.

    The write and its preview judge the same held money; sharing this
    keeps the preview's slices identical to what the write unwinds.
    """
    column, party_id, party = resolve_party(repo, team_id, player_id, "refund_party")
    payments, sources = _held_money(repo, column, party_id)
    return column, party_id, party, payments, refund_waterfall(amount_cents, sources)


@atomic("refund_party", reason=True)
def refund_party(repo: Repository, *, amount_cents: int, refunded_on: str,
                 reason: str, actor: str, at: str,
                 team_id: int | None = None, player_id: int | None = None) -> dict[str, object]:
    """Refund held money to one party, unwinding allocations newest-first."""
    parse_date(refunded_on, field="refunded_on")
    column, party_id, party, payments, refund_verdict = _refund_verdict(
        repo, amount_cents, team_id, player_id)
    refund_verdict.require_ok("refund_blocked")
    refunded_by_payment: dict[int, int] = {}
    touched_invoices: set[int] = set()
    for slice_row in refund_verdict.slices:
        refunded_by_payment[slice_row.payment_id] = (
            refunded_by_payment.get(slice_row.payment_id, 0)
            + slice_row.amount_cents)
        if slice_row.kind != "allocated":
            continue
        allocation_id = int(slice_row.source_id.split("-", 1)[1])
        if slice_row.remaining_cents:
            repo.update("allocation", allocation_id,
                        {"amount_cents": slice_row.remaining_cents}, actor=actor, at=at)
        if not slice_row.remaining_cents:
            repo.domain_transition(
                "allocation", allocation_id, "reversed", actor, at, reason=reason)
        touched_invoices.add(int(slice_row.invoice_id or 0))
    for payment in payments:
        payment_id = int(payment["id"])
        refunded = refunded_by_payment.get(payment_id, 0)
        if not refunded:
            continue
        allocated_now = repo.store.scalar_int(
            "SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
            " WHERE payment_id = ? AND status = 'active'", (payment_id,))
        # Prior refunds already left held money via the derived pair.
        held = (int(payment["allocated_cents"] or 0)
                + int(payment["unallocated_cents"] or 0) - refunded)
        repo.set_derived("payment", payment_id, {"allocated_cents": allocated_now,
                          "unallocated_cents": held - allocated_now}, at=at)
        if held == 0:
            repo.domain_transition("payment", payment_id, "refunded", actor, at, reason=reason)
    invoices = [sync_invoice_status(repo, invoice_id, actor=actor, at=at, as_of=refunded_on)
                for invoice_id in sorted(touched_invoices)]
    refund_payment = repo.create("payment",
        {"team_id": team_id, "player_id": player_id,
         "received_on": refunded_on, "amount_cents": amount_cents,
         "method": "bank-transfer", "reference": f"Refund: {reason}"},
        actor=actor, at=at, status="refunded")
    repo.set_derived("payment", int(refund_payment["id"]),
                     {"allocated_cents": 0, "unallocated_cents": 0}, at=at)
    return {"party": party.get("name") or party.get("full_name"),
            "party_column": column, "party_id": party_id, "refund_cents": amount_cents,
            "available_cents": refund_verdict.available_cents,
            "slices": _slice_rows(refund_verdict), "invoices": invoices,
            "refund_payment": repo.get("payment", int(refund_payment["id"]))}


def refund_preview(repo: Repository, *, amount_cents: int,
                   team_id: int | None = None, player_id: int | None = None) -> dict[str, object]:
    """Preview a party refund's slices without unwinding anything."""
    column, party_id, party, _payments, refund_verdict = _refund_verdict(
        repo, amount_cents, team_id, player_id)
    return {"party": party.get("name") or party.get("full_name"),
            "party_column": column, "party_id": party_id, "amount_cents": amount_cents,
            "available_cents": refund_verdict.available_cents,
            "ok": refund_verdict.ok, "blockers": list(refund_verdict.blockers),
            "slices": _slice_rows(refund_verdict)}


def unwind_invoice_allocations(repo: Repository, invoice_id: int, amount_cents: int,
                               *, actor: str, at: str, reason: str) -> int:
    """Unwind active allocations to one invoice, newest first.

    Cash leaving held money must shrink the allocations that held it
    and each source payment's derived pair, or the same cents stay
    refundable and allocatable a second time.  Returns the amount
    actually unwound (the caller refuses if it falls short).
    """
    remaining = amount_cents
    touched: dict[int, int] = {}
    allocations = repo.store.query(
        "SELECT id, payment_id, amount_cents FROM allocations"
        " WHERE invoice_id = ? AND status = 'active' ORDER BY id DESC",
        (invoice_id,))
    for allocation in allocations:
        if remaining <= 0:
            break
        take = min(int(allocation["amount_cents"]), remaining)
        left = int(allocation["amount_cents"]) - take
        if left:
            repo.update("allocation", int(allocation["id"]),
                        {"amount_cents": left}, actor=actor, at=at)
        else:
            repo.domain_transition("allocation", int(allocation["id"]),
                                   "reversed", actor, at, reason=reason)
        payment_id = int(allocation["payment_id"])
        touched[payment_id] = touched.get(payment_id, 0) + take
        remaining -= take
    for payment_id, refunded in touched.items():
        payment = repo.get("payment", payment_id)
        allocated_now = repo.store.scalar_int(
            "SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
            " WHERE payment_id = ? AND status = 'active'", (payment_id,))
        held = (int(payment["allocated_cents"] or 0)
                + int(payment["unallocated_cents"] or 0) - refunded)
        repo.set_derived("payment", payment_id,
                         {"allocated_cents": allocated_now,
                          "unallocated_cents": held - allocated_now}, at=at)
        if held == 0:
            repo.domain_transition("payment", payment_id, "refunded",
                                   actor, at, reason=reason)
    return amount_cents - remaining
