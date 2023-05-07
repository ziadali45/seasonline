"""Operations declarations: bookings, communications, documents, awards."""

from __future__ import annotations

from seasonline.specs import F, Entity, choice, derived, ref, register, req

register(
    Entity(
        "venue-booking",
        fields=(
            ref("venue_id", "venue", required=True),
            ref("fixture_id", "fixture"),
            req("booked_on", "date"),
            req("starts_at", "time"),
            req("ends_at", "time"),
            F("pitch", "int", default=1, minimum=1, maximum=50),
            F("purpose"),
            F("cost_cents", "cents", default=0, minimum=0),
        ),
        statuses=("requested", "confirmed", "cancelled", "completed"),
        domain_managed=True,
        label_field="booked_on",
    )
)

register(
    Entity(
        "communication",
        fields=(
            choice("audience", ("all-teams", "division", "team", "officials", "players"),
                   required=True),
            ref("division_id", "division"),
            ref("team_id", "team"),
            req("subject"),
            req("body"),
            F("scheduled_on", "date"),
            F("sent_on", "date"),
            derived("recipients"),
        ),
        statuses=("draft", "scheduled", "sent", "cancelled"),
        domain_managed=True,
        label_field="subject",
    )
)

register(
    Entity(
        "document",
        fields=(
            choice("owner_type", ("league", "team", "player", "venue", "official"),
                   required=True),
            req("owner_id", "int", minimum=1),
            req("title"),
            choice("document_type", ("insurance", "constitution", "risk-assessment",
                                     "consent-form", "licence", "other"), default="other"),
            F("issued_on", "date"),
            F("expires_on", "date"),
            F("reference"),
        ),
        statuses=("valid", "expiring", "expired", "superseded"),
        domain_managed=True,
        label_field="title",
    )
)

register(
    Entity(
        "award",
        fields=(
            ref("season_id", "season", required=True),
            req("name"),
            choice("category", ("player", "team", "official", "volunteer"), default="player"),
            ref("player_id", "player"),
            ref("team_id", "team"),
            F("awarded_on", "date"),
            F("citation"),
        ),
        statuses=("nominated", "shortlisted", "awarded", "withdrawn"),
        unique=(("season_id", "name"),),
    )
)

register(
    Entity(
        "kit-item",
        fields=(
            ref("team_id", "team", required=True),
            req("description"),
            choice("item_type", ("shirts", "shorts", "socks", "balls", "bibs", "other"),
                   default="other"),
            F("quantity", "int", default=0, minimum=0),
            F("condition_notes"),
            F("replacement_cost_cents", "cents", default=0, minimum=0),
        ),
        statuses=("in-stock", "issued", "damaged", "retired"),
        label_field="description",
    )
)

register(
    Entity(
        "incident",
        fields=(
            ref("fixture_id", "fixture"),
            ref("venue_id", "venue"),
            req("occurred_on", "date"),
            choice("severity", ("minor", "moderate", "serious", "critical"), default="minor"),
            req("description"),
            F("reported_by"),
            F("resolution"),
        ),
        statuses=("reported", "investigating", "resolved", "closed"),
        label_field="description",
    )
)

register(
    Entity(
        "task",
        fields=(
            req("title"),
            F("detail"),
            F("due_on", "date"),
            F("assignee"),
            choice("priority", ("low", "normal", "high", "urgent"), default="normal"),
            ref("season_id", "season"),
            ref("team_id", "team"),
        ),
        statuses=("open", "in-progress", "done", "cancelled"),
        label_field="title",
    )
)

register(
    Entity(
        "waitlist-entry",
        fields=(
            ref("division_id", "division", required=True),
            req("team_name"),
            F("contact_name"),
            F("contact_email"),
            req("joined_on", "date"),
            F("offered_on", "date"),
            F("offer_expires_on", "date"),
        ),
        statuses=("waiting", "offered", "accepted", "declined", "expired", "withdrawn"),
        domain_managed=True,
        label_field="team_name",
    )
)
