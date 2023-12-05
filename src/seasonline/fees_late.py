"""Tiered late fees from the arrears escalation ladder.

The fee rate follows the invoice's escalation stage at ``as_of``
(warning 2.5%, final-notice 5%, suspension-referral 10%) and is
charged on the principal balance only, never compounding on earlier
late-fee lines.  Each charge is marked ``Tiered late fee <stage>
<YYYY-MM>`` on the invoice, so rerunning in the same month and stage
adds nothing; a later month or a higher stage charges again.
"""

from __future__ import annotations

from seasonline.domain_fees import add_invoice_line, sync_invoice_status
from seasonline.fees_escalation import stage_for
from seasonline.money import percent_cents
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import parse_date


@atomic("apply_tiered_late_fees", as_of=True)
def apply_tiered_late_fees(
    repo: Repository, *, as_of: str, actor: str, at: str) -> list[Row]:
    """Charge stage-tiered late fees, idempotent per stage and month."""
    tiered_on = parse_date(as_of, field="as_of")
    month = tiered_on.strftime("%Y-%m")
    tiered_overdue = repo.store.query(
        "SELECT i.id, i.due_on, i.balance_cents,"
        " COALESCE((SELECT SUM(amount_cents) FROM invoice_lines"
        "   WHERE invoice_id = i.id AND status = 'active'"
        "   AND (description LIKE 'Late fee %'"
        "        OR description LIKE 'Tiered late fee %')), 0)"
        "   AS late_fee_cents"
        " FROM invoices i"
        " WHERE i.status IN ('issued','part-paid','overdue')"
        " AND i.balance_cents > 0 AND i.due_on < ?"
        " ORDER BY i.due_on, i.id", (as_of,))
    charged: list[Row] = []
    for invoice in tiered_overdue:
        stage = stage_for((tiered_on - parse_date(str(invoice["due_on"]))).days)
        basis_points = int(str(stage["late_fee_basis_points"]))
        principal = int(invoice["balance_cents"]) - int(
            invoice["late_fee_cents"] or 0)
        fee = percent_cents(principal, basis_points) if principal > 0 else 0
        marker = f"Tiered late fee {stage['stage']} {month}"
        tiered_marker = repo.store.query_one(
            "SELECT id FROM invoice_lines WHERE invoice_id = ?"
            " AND description = ? AND status = 'active'",
            (int(invoice["id"]), marker))
        if fee > 0 and tiered_marker is None:
            charged.append(add_invoice_line(
                repo, int(invoice["id"]), description=marker, quantity=1,
                unit_cents=fee, actor=actor, at=at))
            sync_invoice_status(repo, int(invoice["id"]), actor=actor, at=at,
                                as_of=as_of)
    return charged
