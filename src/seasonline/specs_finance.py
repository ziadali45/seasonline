"""Finance declarations: fee schedules, invoices, payments, credits."""

from __future__ import annotations

from seasonline.specs import F, Entity, choice, derived, ref, register, req

register(
    Entity(
        "fee-schedule",
        fields=(
            ref("season_id", "season", required=True),
            req("name"),
            choice("applies_to", ("team", "player", "official"), default="team"),
            req("amount_cents", "cents", minimum=0),
            F("due_days", "int", default=30, minimum=0, maximum=365),
            F("late_fee_basis_points", "int", default=0, minimum=0, maximum=10000),
            F("instalments", "int", default=1, minimum=1, maximum=24),
            F("notes"),
        ),
        statuses=("draft", "active", "retired", "archived"),
        unique=(("season_id", "name"),),
    )
)

register(
    Entity(
        "invoice",
        fields=(
            ref("season_id", "season", required=True),
            ref("team_id", "team"),
            ref("player_id", "player"),
            ref("fee_schedule_id", "fee-schedule"),
            req("issued_on", "date"),
            req("due_on", "date"),
            req("description"),
            derived("total_cents", "cents"),
            derived("paid_cents", "cents"),
            derived("credited_cents", "cents"),
            derived("balance_cents", "cents"),
        ),
        statuses=("draft", "issued", "part-paid", "paid", "overdue", "void", "written-off"),
        domain_managed=True,
        label_field="description",
    )
)

register(
    Entity(
        "invoice-line",
        fields=(
            ref("invoice_id", "invoice", required=True),
            req("description"),
            req("quantity", "int", minimum=1, maximum=100000),
            req("unit_cents", "cents"),
            derived("amount_cents", "cents"),
        ),
        statuses=("active", "void"),
        domain_managed=True,
        label_field="description",
    )
)

register(
    Entity(
        "payment",
        fields=(
            ref("invoice_id", "invoice"),
            ref("team_id", "team"),
            ref("player_id", "player"),
            req("received_on", "date"),
            req("amount_cents", "cents", minimum=1),
            choice("method", ("bank-transfer", "card", "cash", "cheque", "other"),
                   default="bank-transfer"),
            F("reference"),
            derived("allocated_cents", "cents"),
            derived("unallocated_cents", "cents"),
        ),
        statuses=("received", "allocated", "part-allocated", "reversed", "refunded"),
        domain_managed=True,
        label_field="received_on",
    )
)

register(
    Entity(
        "allocation",
        fields=(
            ref("payment_id", "payment", required=True),
            ref("invoice_id", "invoice", required=True),
            req("amount_cents", "cents", minimum=1),
            req("allocated_on", "date"),
        ),
        statuses=("active", "reversed"),
        domain_managed=True,
        label_field="allocated_on",
    )
)

register(
    Entity(
        "credit-note",
        fields=(
            ref("invoice_id", "invoice", required=True),
            req("issued_on", "date"),
            req("amount_cents", "cents", minimum=1),
            req("reason"),
            derived("applied_cents", "cents"),
        ),
        statuses=("draft", "issued", "applied", "void"),
        domain_managed=True,
        label_field="reason",
    )
)

register(
    Entity(
        "fine",
        fields=(
            ref("team_id", "team"),
            ref("player_id", "player"),
            ref("case_id", "discipline-case"),
            req("imposed_on", "date"),
            req("amount_cents", "cents", minimum=1),
            req("reason"),
            ref("invoice_id", "invoice"),
        ),
        statuses=("imposed", "invoiced", "paid", "waived", "overturned"),
        domain_managed=True,
        label_field="reason",
    )
)

register(
    Entity(
        "sponsor",
        fields=(
            req("name"),
            F("contact_name"),
            F("contact_email"),
            F("package_name"),
            F("amount_cents", "cents", default=0, minimum=0),
            F("starts_on", "date"),
            F("ends_on", "date"),
            derived("invoiced_cents", "cents"),
        ),
        statuses=("prospect", "active", "expired", "archived"),
        unique=(("name",),),
    )
)
