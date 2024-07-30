"""Payments, allocation, reversal and credit notes.

Money movement against invoices: recording, FIFO allocation, reversal and
credit application.  Invoice totals/status are maintained by domain_fees;
this module owns the payment side of the ledger and refuses over-allocation
rather than clamping it.
"""

from __future__ import annotations

from seasonline.domain_fees import (
    add_invoice_line,
    refresh_invoice,
    refresh_sponsor_invoiced,
    sync_invoice_status,
)
from seasonline.errors import InputError, RefusalError, refuse_status, require_positive
from seasonline.money import percent_cents, stored_balance_cents
from seasonline.repository import Repository, atomic
from seasonline.sql_shapes import (
    INVOICE_PARTY_JOIN,
    OVERDUE_INVOICE_CLAUSE,
    UNALLOCATED_PAYMENTS,
    ClauseBuilder,
    open_invoice_clause,
)
from seasonline.store import Row
from seasonline.timeutil import parse_date


@atomic("record_payment")
def record_payment(
    repo: Repository, *, received_on: str, amount_cents: int, actor: str, at: str,
    team_id: int | None = None, player_id: int | None = None,
    invoice_id: int | None = None, method: str = "bank-transfer",
    reference: str = "", ) -> dict[str, object]:
    """Record a payment and allocate FIFO (or to the named payment_invoice)."""
    parse_date(received_on, field="received_on")
    require_positive(amount_cents, "payment_amount",
                     "payment amount must be positive")
    if team_id is None and player_id is None and invoice_id is None:
        raise InputError("payment_party", "a payment needs a team, player or payment_invoice")
    if invoice_id is not None:
        payment_invoice = repo.get("invoice", invoice_id)
        team_id = team_id if team_id is not None else payment_invoice["team_id"]
        player_id = player_id if player_id is not None else payment_invoice["player_id"]
    payment = repo.create(
        "payment",
        { "invoice_id": invoice_id, "team_id": team_id, "player_id": player_id,
            "received_on": received_on, "amount_cents": amount_cents,
            "method": method, "reference": reference or None,},
        actor=actor, at=at, status="received",
    )
    allocations = allocate_payment(
        repo, int(payment["id"]), actor=actor, at=at, as_of=received_on,
        invoice_id=invoice_id,
    )
    return {"payment": repo.get("payment", int(payment["id"])),
            "allocations": allocations}


@atomic("allocate_payment", as_of=True)
def allocate_payment(
    repo: Repository, payment_id: int, *, actor: str, at: str, as_of: str,
    invoice_id: int | None = None, ) -> list[Row]:
    payment = repo.get("payment", payment_id)
    refuse_status(payment, ("reversed", "refunded"), "payment_closed", "payment")
    allocated = repo.store.scalar_int(
        "SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
        " WHERE payment_id = ? AND status = 'active'", (payment_id,))
    remaining = int(payment["amount_cents"]) - allocated
    if remaining <= 0:
        raise RefusalError("payment_fully_allocated", "payment has nothing left")
    if invoice_id is not None:
        targets = [repo.get("invoice", invoice_id)]
    if invoice_id is None:
        target_filter = ClauseBuilder(
            open_invoice_clause(), "balance_cents > 0")
        target_filter.add_if(payment["team_id"] is not None,
                             "team_id = ?", payment["team_id"])
        target_filter.add_if(payment["player_id"] is not None,
                             "player_id = ?", payment["player_id"])
        targets = repo.store.query(
            "SELECT * FROM invoices" + target_filter.where_sql
            + " ORDER BY due_on, id", target_filter.bound)
    created_allocations: list[Row] = []
    for invoice in targets:
        if remaining <= 0:
            break
        refuse_status(invoice, ("void", "written-off", "draft", "paid"),
                      "invoice_not_allocatable", f"invoice {invoice['id']}")
        balance = stored_balance_cents(invoice)
        if balance > 0:
            amount = min(remaining, balance)
            created_allocations.append(repo.create(
                "allocation",
                {"payment_id": payment_id, "invoice_id": int(invoice["id"]),
                 "amount_cents": amount, "allocated_on": as_of},
                actor=actor, at=at, status="active"))
            remaining -= amount
            sync_invoice_status(repo, int(invoice["id"]),
                                 actor=actor, at=at, as_of=as_of)
    total_allocated = int(payment["amount_cents"]) - remaining
    repo.set_derived("payment", payment_id,
                     {"allocated_cents": total_allocated,
                      "unallocated_cents": remaining}, at=at)
    target_status = "allocated" if remaining == 0 else "part-allocated"
    if created_allocations and payment["status"] != target_status:
        repo.domain_transition("payment", payment_id, target_status, actor, at)
    return created_allocations


@atomic("reverse_payment", reason=True, as_of=True)
def reverse_payment(
    repo: Repository, payment_id: int, *, actor: str, at: str, reason: str,
    as_of: str, ) -> Row:
    payment = repo.get("payment", payment_id)
    refuse_status(payment, ("reversed", "refunded"), "payment_closed", "payment")
    for allocation in repo.list_rows(
        "allocation", status="active", filters={"payment_id": payment_id}
    ):
        repo.domain_transition(
            "allocation", int(allocation["id"]), "reversed", actor, at, reason=reason)
        sync_invoice_status(repo, int(allocation["invoice_id"]),
                             actor=actor, at=at, as_of=as_of)
    repo.set_derived("payment", payment_id,
                     {"allocated_cents": 0,
                      "unallocated_cents": int(payment["amount_cents"])}, at=at)
    return repo.domain_transition("payment", payment_id, "reversed", actor, at, reason=reason)


@atomic("issue_credit_note", reason=True)
def issue_credit_note(
    repo: Repository, invoice_id: int, *, amount_cents: int, issued_on: str,
    reason: str, actor: str, at: str, ) -> Row:
    parse_date(issued_on, field="issued_on")
    require_positive(amount_cents, "credit_amount",
                     "credit amount must be positive")
    credited_invoice = refresh_invoice(repo, invoice_id, at=at)
    refuse_status(credited_invoice, ("void", "written-off", "draft"),
                  "invoice_not_creditable", "invoice")
    if amount_cents > int(credited_invoice["balance_cents"] or 0):
        raise RefusalError("credit_exceeds_balance",
                           "credit exceeds the invoice balance")
    note = repo.create(
        "credit-note",
        {"invoice_id": invoice_id, "issued_on": issued_on,
         "amount_cents": amount_cents, "reason": reason},
        actor=actor, at=at, status="issued",
    )
    repo.set_derived("credit-note", int(note["id"]),
                     {"applied_cents": amount_cents}, at=at)
    repo.domain_transition("credit-note", int(note["id"]), "applied", actor, at)
    sync_invoice_status(repo, invoice_id, actor=actor, at=at, as_of=issued_on)
    return repo.get("credit-note", int(note["id"]))


@atomic("void_invoice", reason=True)
def void_invoice(repo: Repository, invoice_id: int, *, actor: str, at: str, reason: str) -> Row:
    voided_invoice = refresh_invoice(repo, invoice_id, at=at)
    refuse_status(voided_invoice, ("void", "written-off"),
                  "invoice_closed", "invoice")
    if int(voided_invoice["paid_cents"] or 0) > 0:
        raise RefusalError("invoice_has_payments",
                           "reverse payments before voiding this invoice")
    voided_row = repo.domain_transition("invoice", invoice_id, "void",
                                        actor, at, reason=reason)
    if voided_row.get("sponsor_id") is not None:
        refresh_sponsor_invoiced(repo, int(voided_row["sponsor_id"]), at=at)
    return voided_row


@atomic("apply_late_fees", as_of=True)
def apply_late_fees(
    repo: Repository, *, as_of: str, actor: str, at: str) -> list[Row]:
    """Add a late-fee line to overdue invoices under schedules that define one.

    Idempotent per invoice per as_of month: a second run in the same month
    finds its own line and skips, rather than stacking fees silently.
    """
    late_fee_on = parse_date(as_of, field="as_of")
    month = late_fee_on.strftime("%Y-%m")
    created_late_fees: list[Row] = []
    overdue = repo.store.query(
        "SELECT i.id, i.balance_cents, s.late_fee_basis_points FROM invoices i"
        " JOIN fee_schedules s ON s.id = i.fee_schedule_id"
        " WHERE " + open_invoice_clause("i") + " AND i.due_on < ?"
        " AND i.balance_cents > 0 AND s.late_fee_basis_points > 0 ORDER BY i.id",
        (late_fee_on.isoformat(),),
    )
    marker = f"Late fee {month}"
    already = {
        int(row["invoice_id"])
        for row in repo.store.query("SELECT DISTINCT invoice_id FROM invoice_lines"
            " WHERE description = ? AND status = 'active'",
            (marker,),
        )}
    for invoice in [row for row in overdue
                    if int(row["id"]) not in already]:
        fee = percent_cents(int(invoice["balance_cents"]),
                            int(invoice["late_fee_basis_points"]))
        if fee <= 0:
            continue  # a zero-cent fee line would only add noise
        line = add_invoice_line(repo, int(invoice["id"]), description=marker,
                                quantity=1, unit_cents=fee, actor=actor, at=at)
        sync_invoice_status(repo, int(invoice["id"]),
                             actor=actor, at=at,
                             as_of=late_fee_on.isoformat())
        created_late_fees.append(line)
    return created_late_fees


def arrears(repo: Repository, *, as_of: str) -> list[Row]:
    """Open balances past due, oldest first, with days overdue."""
    arrears_on = parse_date(as_of, field="as_of").isoformat()
    return repo.store.query("SELECT i.id AS invoice_id, i.description, i.due_on, i.balance_cents,"
        " CAST(julianday(?) - julianday(i.due_on) AS INTEGER) AS days_overdue,"
        + INVOICE_PARTY_JOIN +
        OVERDUE_INVOICE_CLAUSE +
        " ORDER BY i.due_on, i.id", (arrears_on, arrears_on))


def team_statement(
    repo: Repository, team_id: int, *, season_id: int, as_of: str) -> dict[str, object]:
    """One team's season ledger: billed, paid, credited, still owed.

    Totals come from invoice derived columns in one aggregate query, so the
    statement reconciles with the invoices it summarises by construction.
    """
    statement_on = parse_date(as_of, field="as_of").isoformat()
    team = repo.get("team", team_id)
    statement_totals = repo.store.query_one(
        "SELECT COUNT(*) AS invoices,"
        " COALESCE(SUM(total_cents), 0) AS billed_cents,"
        " COALESCE(SUM(paid_cents), 0) AS paid_cents,"
        " COALESCE(SUM(balance_cents), 0) AS balance_cents,"
        " COALESCE(SUM(CASE WHEN due_on < ? AND balance_cents > 0"
        "              THEN balance_cents ELSE 0 END), 0) AS overdue_cents,"
        " COALESCE(SUM(CASE WHEN due_on < ? AND balance_cents > 0"
        "              THEN 1 ELSE 0 END), 0) AS overdue_invoices"
        " FROM invoices WHERE team_id = ? AND season_id = ?"
        " AND status != 'void'",
        (statement_on, statement_on, team_id, season_id),
    ) or {}
    unallocated = repo.store.scalar_int(
        UNALLOCATED_PAYMENTS + " AND team_id = ?",
        (team_id,),
    )
    return { "team_id": team_id,
        "team": team["name"],
        "season_id": season_id,
        "as_of": statement_on,
        "invoices": statement_totals.get("invoices", 0),
        "billed_cents": statement_totals.get("billed_cents", 0),
        "paid_cents": statement_totals.get("paid_cents", 0),
        "balance_cents": statement_totals.get("balance_cents", 0),
        "overdue_cents": statement_totals.get("overdue_cents", 0),
        "overdue_invoices": statement_totals.get("overdue_invoices", 0),
        "unallocated_cents": unallocated,}
