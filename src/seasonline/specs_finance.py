"""Finance declarations: fee schedules, invoices, payments, credits."""

from __future__ import annotations

from seasonline.specs import SEASON_NAME, F, choice, declare, derived, ref, req

declare("fee-schedule", (*SEASON_NAME,
        choice("applies_to", ("team", "player", "official"), default="team"),
        req("amount_cents", "cents", minimum=0),
        F("due_days", "int", default=30, minimum=0, maximum=365),
        F("late_fee_basis_points", "int", default=0, minimum=0, maximum=10000),
        F("instalments", "int", default=1, minimum=1, maximum=24), F("notes"),),
    statuses=("draft", "active", "retired", "archived"),
    transitions={"draft": ("active", "archived"), "active": ("retired", "archived"),
                 "retired": ("archived",), "archived": ()},
    unique=(("season_id", "name"),), domain_managed=False)

declare("invoice", (ref("season_id", "season", required=True), ref("team_id", "team"),
        ref("player_id", "player"), ref("sponsor_id", "sponsor"),
        ref("fee_schedule_id", "fee-schedule"),
        req("issued_on", "date"), req("due_on", "date"), req("description"),
        derived("total_cents", "cents"), derived("paid_cents", "cents"),
        derived("credited_cents", "cents"), derived("balance_cents", "cents", minimum=None),),
    statuses=("draft", "issued", "part-paid", "paid", "overdue", "void", "written-off"),
    label_field="description",)

declare("invoice-line", (ref("invoice_id", "invoice", required=True), req("description"),
        req("quantity", "int", minimum=1, maximum=100000), req("unit_cents", "cents", minimum=0),
        derived("amount_cents", "cents"),),
    statuses=("active", "void"), label_field="description",)

declare("payment", (
        ref("invoice_id", "invoice"), ref("team_id", "team"), ref("player_id", "player"),
        req("received_on", "date"), req("amount_cents", "cents", minimum=1),
        choice("method", ("bank-transfer", "card", "cash", "cheque", "other"),
               default="bank-transfer"),
        F("reference"), derived("allocated_cents", "cents"), derived("unallocated_cents", "cents"),
    ), statuses=("received", "allocated", "part-allocated", "reversed", "refunded"),
    label_field="received_on",)

declare("allocation", (
        ref("payment_id", "payment", required=True), ref("invoice_id", "invoice", required=True),
        req("amount_cents", "cents", minimum=1), req("allocated_on", "date"),),
    statuses=("active", "reversed"), label_field="allocated_on",)

declare("credit-note", (ref("invoice_id", "invoice", required=True), req("issued_on", "date"),
        req("amount_cents", "cents", minimum=1), req("reason"), derived("applied_cents", "cents"),
    ), statuses=("draft", "issued", "applied", "void"), label_field="reason",
)

declare("fine", (
        ref("team_id", "team"), ref("player_id", "player"), ref("case_id", "discipline-case"),
        req("imposed_on", "date"), req("amount_cents", "cents", minimum=1), req("reason"),
        ref("invoice_id", "invoice"),),
    statuses=("imposed", "invoiced", "paid", "waived", "overturned"), label_field="reason",)

declare("sponsor", (req("name"), F("contact_name"), F("contact_email"), F("package_name"),
        F("amount_cents", "cents", default=0, minimum=0), F("starts_on", "date"),
        F("ends_on", "date"), derived("invoiced_cents", "cents"),),
    statuses=("prospect", "active", "expired", "archived"),
    transitions={"prospect": ("active", "archived"), "active": ("expired", "archived"),
                 "expired": ("active", "archived"), "archived": ()},
    unique=(("name",),), domain_managed=False)

declare("write-off-request", (ref("invoice_id", "invoice", required=True),
        req("amount_cents", "cents", minimum=1), req("reason"),
        req("requested_by"), req("requested_on", "date"),
        F("decided_by"), F("decided_on", "date"), F("decision_notes"),
        ref("credit_note_id", "credit-note"),),
    statuses=("requested", "approved", "rejected", "applied"),
    transitions={"requested": ("approved", "rejected"),
                 "approved": ("applied",), "rejected": (), "applied": ()}, label_field="reason",
)
