"""Arrears escalation stages by days overdue at an explicit date.

One stage ladder drives reminders, late-fee tiers and the escalation
report, so an invoice cannot be a ``warning`` in one view and a
``final-notice`` in another.  Stage boundaries are inclusive at the
top: day 7 is still a reminder, day 8 escalates to a warning.
"""

from __future__ import annotations

from datetime import timedelta

from seasonline.errors import InputError
from seasonline.repository import Repository
from seasonline.sql_shapes import INVOICE_PARTY_JOIN
from seasonline.timeutil import parse_date

# (stage, max days overdue or None, late-fee basis points, next action)
STAGES = (
    ("current", 0, 0, "none"),
    ("reminder", 7, 0, "send reminder"),
    ("warning", 30, 250, "send warning"),
    ("final-notice", 60, 500, "send final notice"),
    ("suspension-referral", None, 1000, "refer for suspension"),
)


def stage_for(days_overdue: int) -> dict[str, object]:
    """Escalation stage for a signed days-overdue count."""
    for index, (stage, ceiling, basis_points, action) in enumerate(STAGES):
        if ceiling is None or days_overdue <= ceiling:
            next_stage = (STAGES[index + 1][0]
                          if index + 1 < len(STAGES) else None)
            return {"stage": stage, "stage_index": index,
                    "late_fee_basis_points": basis_points,
                    "next_action": action, "next_stage": next_stage,
                    "days_until_next_stage": (
                        None if ceiling is None
                        else ceiling - days_overdue + 1)}
    raise InputError("escalation_stage", "unreachable stage ladder")


def escalation_report(repo: Repository, *, as_of: str) -> dict[str, object]:
    """Every open balance with its escalation stage at ``as_of``."""
    escalation_on = parse_date(as_of, field="as_of")
    open_rows = repo.store.query(
        "SELECT i.id AS invoice_id, i.description, i.due_on,"
        " i.balance_cents," + INVOICE_PARTY_JOIN +
        " AND i.balance_cents > 0 ORDER BY i.due_on, i.id")
    invoices: list[dict[str, object]] = []
    summary: dict[str, dict[str, int]] = {
        stage: {"invoices": 0, "balance_cents": 0}
        for stage, _ceiling, _bps, _action in STAGES}
    for invoice_row in open_rows:
        due = parse_date(str(invoice_row["due_on"]))
        days_overdue = (escalation_on - due).days
        stage = stage_for(days_overdue)
        stage_name = str(stage["stage"])
        summary[stage_name]["invoices"] += 1
        summary[stage_name]["balance_cents"] += int(invoice_row["balance_cents"])
        until_next = stage["days_until_next_stage"]
        invoices.append({
            "invoice_id": invoice_row["invoice_id"],
            "description": invoice_row["description"], "due_on": invoice_row["due_on"],
            "balance_cents": invoice_row["balance_cents"],
            "team_name": invoice_row["team_name"], "player_name": invoice_row["player_name"],
            "days_overdue": days_overdue, **stage,
            "next_stage_on": (
                None if until_next is None else
                (escalation_on + timedelta(days=int(str(until_next)))).isoformat())})
    return {"as_of": as_of, "invoices": invoices, "summary": summary,
            "open_balance_cents": sum(
                int(open_row["balance_cents"]) for open_row in open_rows),
            "escalated_cents": sum(
                tally["balance_cents"] for stage_name, tally in summary.items()
                if stage_name not in ("current", "reminder"))}
