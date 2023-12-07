"""Payment-plan status: paid allocation across dated instalments.

The plan is regenerated from the invoice total with the exact-split
home, then cash paid plus credit applied is allocated oldest-first.
An instalment past due with money still owing is ``missed``; the
catch-up amount is exactly the missed remainder, and the plan is
complete only when every instalment is covered.
"""

from __future__ import annotations

from seasonline.domain_fees import refresh_invoice
from seasonline.errors import RefusalError
from seasonline.fees_planning import instalment_plan
from seasonline.repository import Repository
from seasonline.timeutil import parse_date


def plan_status(
    repo: Repository, invoice_id: int, *, count: int, first_due: str,
    as_of: str, cadence: str = "monthly") -> dict[str, object]:
    """Instalment-by-instalment status of an invoice payment plan."""
    plan_on = parse_date(as_of, field="as_of")
    plan_invoice = refresh_invoice(repo, invoice_id, at=f"{as_of}T00:00:00Z")
    total_cents = int(plan_invoice["total_cents"] or 0)
    if total_cents <= 0:
        raise RefusalError("plan_invoice_empty",
                           "invoice has no value to plan")
    covered = int(plan_invoice["paid_cents"] or 0) + int(
        plan_invoice["credited_cents"] or 0)
    plan = instalment_plan(total_cents, count,
                           parse_date(first_due, field="first_due"),
                           cadence=cadence)
    instalments: list[dict[str, object]] = []
    remaining_cover = covered
    for instalment in plan:
        paid_here = min(remaining_cover, instalment.amount_cents)
        remaining_cover -= paid_here
        owing = instalment.amount_cents - paid_here
        status = ("paid" if owing == 0 else
                  "missed" if instalment.due_date < plan_on else
                  "due" if instalment.due_date == plan_on else
                  "part-paid" if paid_here else "upcoming")
        if owing and paid_here and instalment.due_date > plan_on:
            status = "part-paid"
        instalments.append({
            "number": instalment.instalment_number,
            "due_on": instalment.due_date.isoformat(),
            "amount_cents": instalment.amount_cents,
            "paid_cents": paid_here, "owing_cents": owing,
            "status": status})
    missed = [row for row in instalments if row["status"] == "missed"]
    upcoming = [row for row in instalments if int(str(row["owing_cents"])) > 0]
    return {"invoice_id": invoice_id, "as_of": as_of, "cadence": cadence,
            "total_cents": total_cents, "covered_cents": covered,
            "balance_cents": int(plan_invoice["balance_cents"] or 0),
            "instalments": instalments,
            "missed_count": len(missed),
            "catch_up_cents": sum(int(str(row["owing_cents"]))
                                  for row in missed),
            "next_due_on": upcoming[0]["due_on"] if upcoming else None,
            "complete": not upcoming}


def reschedule_plan(
    repo: Repository, invoice_id: int, *, count: int, first_due: str,
    new_count: int, new_first_due: str, as_of: str,
    cadence: str = "monthly") -> dict[str, object]:
    """Reschedule the remaining balance into a fresh exact plan.

    Missed instalments do not vanish: their owing cents are part of
    the balance being rescheduled, named separately so the operator
    sees how much of the new plan is catch-up.  A settled invoice
    refuses rather than producing an empty plan.
    """
    reschedule_on = parse_date(as_of, field="as_of")
    first = parse_date(new_first_due, field="new_first_due")
    if first < reschedule_on:
        raise RefusalError(
            "plan_reschedule_past",
            f"first due {new_first_due} is before as_of {as_of}")
    current = plan_status(repo, invoice_id, count=count,
                          first_due=first_due, as_of=as_of, cadence=cadence)
    balance = int(str(current["balance_cents"]))
    if balance <= 0:
        raise RefusalError(
            "plan_already_complete",
                           "invoice balance is settled; nothing to reschedule")
    fresh = instalment_plan(balance, new_count, first, cadence=cadence)
    return {"invoice_id": invoice_id, "as_of": as_of,
            "cadence": cadence, "rescheduled_cents": balance,
            "catch_up_cents": current["catch_up_cents"],
            "missed_count": current["missed_count"],
            "instalments": [
                {"number": item.instalment_number,
                 "due_on": item.due_date.isoformat(),
                 "amount_cents": item.amount_cents} for item in fresh],
            "total_cents": sum(item.amount_cents for item in fresh)}
