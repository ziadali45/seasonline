"""Fees: invoice generation, payments, allocation, credits, arrears.

Invoice totals are derived from lines; paid/credited/balance are derived
from allocations and applied credit notes, recomputed in the same
transaction as every money movement.  Payments allocate FIFO to the oldest
open invoice unless the operator names one.  Over-allocation and allocating
to a void invoice are refused -- money never silently clamps.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.money import percent_cents, split_cents
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date

OPEN_INVOICE = ("issued", "part-paid", "overdue")


def refresh_invoice(repo: Repository, invoice_id: int, *, at: str) -> Row:
    totals = repo.store.query_one(
        "SELECT"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM invoice_lines"
        "   WHERE invoice_id = ? AND status = 'active') AS total,"
        " (SELECT COALESCE(SUM(amount_cents),0) FROM allocations"
        "   WHERE invoice_id = ? AND status = 'active') AS paid,"
        " (SELECT COALESCE(SUM(applied_cents),0) FROM credit_notes"
        "   WHERE invoice_id = ? AND status = 'applied') AS credited",
        (invoice_id, invoice_id, invoice_id),
    ) or {}
    total = int(totals.get("total") or 0)
    paid = int(totals.get("paid") or 0)
    credited = int(totals.get("credited") or 0)
    balance = total - paid - credited
    repo.set_derived(
        "invoice", invoice_id,
        {"total_cents": total, "paid_cents": paid,
         "credited_cents": credited, "balance_cents": balance},
        at=at,
    )
    return repo.get("invoice", invoice_id)


def sync_invoice_status(repo: Repository, invoice_id: int, *, actor: str, at: str,
                         as_of: str) -> Row:
    invoice = refresh_invoice(repo, invoice_id, at=at)
    if invoice["status"] in ("draft", "void", "written-off"):
        return invoice
    balance = int(invoice["balance_cents"] or 0)
    paid = int(invoice["paid_cents"] or 0) + int(invoice["credited_cents"] or 0)
    if balance <= 0:
        target = "paid"
    elif paid > 0:
        target = "part-paid"
    elif as_of > str(invoice["due_on"]):
        target = "overdue"
    else:
        target = "issued"
    if target != invoice["status"]:
        return repo.transition("invoice", invoice_id, target,
                               actor=actor, at=at, domain=True)
    return invoice


def create_invoice(
    repo: Repository, *, season_id: int, issued_on: str, description: str,
    actor: str, at: str, team_id: int | None = None, player_id: int | None = None,
    due_on: str | None = None, fee_schedule_id: int | None = None,
) -> Row:
    issued = parse_date(issued_on, field="issued_on")
    if team_id is None and player_id is None:
        raise InputError("invoice_party", "an invoice needs a team or a player")
    due = due_on
    if due is None:
        days = 30
        if fee_schedule_id is not None:
            schedule = repo.get("fee-schedule", fee_schedule_id)
            days = int(schedule["due_days"])
        due = (issued + timedelta(days=days)).isoformat()
    parse_date(due, field="due_on")
    if due < issued_on:
        raise InputError("invoice_due", "due date is before the issue date")
    return repo.create(
        "invoice",
        {
            "season_id": season_id, "team_id": team_id, "player_id": player_id,
            "fee_schedule_id": fee_schedule_id, "issued_on": issued_on,
            "due_on": due, "description": description,
        },
        actor=actor, at=at, status="draft",
    )


def add_invoice_line(
    repo: Repository, invoice_id: int, *, description: str, quantity: int,
    unit_cents: int, actor: str, at: str,
) -> Row:
    if quantity <= 0:
        raise InputError("line_quantity", "quantity must be positive")
    with repo.store.transaction():
        invoice = repo.get("invoice", invoice_id)
        if invoice["status"] not in ("draft", "issued", "overdue"):
            raise RefusalError("invoice_not_editable", f"invoice is {invoice['status']}")
        line = repo.create(
            "invoice-line",
            {"invoice_id": invoice_id, "description": description,
             "quantity": quantity, "unit_cents": unit_cents},
            actor=actor, at=at, status="active",
        )
        repo.set_derived("invoice-line", int(line["id"]),
                         {"amount_cents": quantity * unit_cents}, at=at)
        refresh_invoice(repo, invoice_id, at=at)
        return repo.get("invoice-line", int(line["id"]))


def issue_invoice(repo: Repository, invoice_id: int, *, actor: str, at: str,
                  as_of: str) -> Row:
    parse_date(as_of, field="as_of")
    with repo.store.transaction():
        invoice = refresh_invoice(repo, invoice_id, at=at)
        if invoice["status"] != "draft":
            raise RefusalError("invoice_not_draft", f"invoice is {invoice['status']}")
        if int(invoice["total_cents"] or 0) <= 0:
            raise RefusalError("invoice_empty", "cannot issue an invoice with no value")
        repo.transition("invoice", invoice_id, "issued", actor=actor, at=at, domain=True)
        return sync_invoice_status(repo, invoice_id, actor=actor, at=at, as_of=as_of)


def generate_team_fees(
    repo: Repository, *, fee_schedule_id: int, issued_on: str, actor: str, at: str,
) -> list[Row]:
    """Invoice every active team in the schedule's season, once.

    Regenerating refuses teams already invoiced under this schedule rather
    than double-charging them; the whole run is one transaction.
    """
    parse_date(issued_on, field="issued_on")
    with repo.store.transaction():
        schedule = repo.get("fee-schedule", fee_schedule_id)
        if schedule["status"] != "active":
            raise RefusalError("schedule_not_active", f"fee schedule is {schedule['status']}")
        if schedule["applies_to"] != "team":
            raise RefusalError("schedule_not_team", "schedule does not apply to teams")
        season_id = int(schedule["season_id"])
        teams = repo.store.query(
            "SELECT t.id, t.name FROM teams t JOIN divisions d ON d.id = t.division_id"
            " WHERE d.season_id = ? AND t.status = 'active' ORDER BY t.name",
            (season_id,),
        )
        invoiced = {
            int(row["team_id"])
            for row in repo.store.query(
                "SELECT DISTINCT team_id FROM invoices"
                " WHERE fee_schedule_id = ? AND status != 'void'"
                " AND team_id IS NOT NULL",
                (fee_schedule_id,),
            )
        }
        created: list[Row] = []
        for team in teams:
            if int(team["id"]) in invoiced:
                continue
            invoice = create_invoice(
                repo, season_id=season_id, team_id=int(team["id"]),
                fee_schedule_id=fee_schedule_id, issued_on=issued_on,
                description=f"{schedule['name']} - {team['name']}",
                actor=actor, at=at,
            )
            shares = split_cents(int(schedule["amount_cents"]),
                                 int(schedule["instalments"]))
            for index, share in enumerate(shares, start=1):
                add_invoice_line(
                    repo, int(invoice["id"]),
                    description=f"{schedule['name']} instalment {index}/{len(shares)}",
                    quantity=1, unit_cents=share, actor=actor, at=at,
                )
            created.append(issue_invoice(repo, int(invoice["id"]),
                                         actor=actor, at=at, as_of=issued_on))
        return created


