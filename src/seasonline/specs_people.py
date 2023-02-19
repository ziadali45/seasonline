"""People declarations: players, registrations, officials, discipline."""

from __future__ import annotations

from seasonline.specs import F, Entity, choice, derived, ref, register, req

register(
    Entity(
        "player",
        fields=(
            req("full_name"),
            req("date_of_birth", "date"),
            F("email"),
            F("phone"),
            F("nationality"),
            F("position"),
            F("shirt_number", "int", minimum=1, maximum=99),
            F("emergency_contact"),
            F("medical_notes"),
            derived("active_registrations"),
            derived("career_goals"),
            derived("career_cards"),
        ),
        statuses=("active", "inactive", "suspended", "retired", "archived"),
        transitions={
            "active": ("inactive", "suspended", "retired"),
            "inactive": ("active", "retired", "archived"),
            "suspended": ("active", "inactive"),
            "retired": ("archived",),
            "archived": (),
        },
        label_field="full_name",
    )
)

register(
    Entity(
        "registration",
        fields=(
            ref("player_id", "player", required=True),
            ref("team_id", "team", required=True),
            ref("season_id", "season", required=True),
            req("registered_on", "date"),
            F("eligible_from", "date"),
            F("eligible_until", "date"),
            F("shirt_number", "int", minimum=1, maximum=99),
            F("consent_recorded", "bool", default=False),
            F("fee_waived", "bool", default=False),
            F("notes"),
        ),
        statuses=("pending", "approved", "rejected", "transferred", "released", "expired"),
        domain_managed=True,
        unique=(("player_id", "season_id", "team_id"),),
        label_field="registered_on",
    )
)

register(
    Entity(
        "official",
        fields=(
            req("full_name"),
            choice("role", ("referee", "assistant", "fourth-official", "assessor"),
                   default="referee"),
            F("qualification_level", "int", default=1, minimum=1, maximum=10),
            F("email"),
            F("phone"),
            F("home_city"),
            F("max_travel_km", "int", minimum=0),
            F("affiliated_team_id", "int"),
            derived("fixtures_officiated"),
            derived("assessments"),
        ),
        statuses=("active", "unavailable", "suspended", "retired", "archived"),
        label_field="full_name",
    )
)

register(
    Entity(
        "official-assignment",
        fields=(
            ref("fixture_id", "fixture", required=True),
            ref("official_id", "official", required=True),
            choice("assignment_role", ("referee", "assistant-1", "assistant-2",
                                       "fourth-official", "assessor"), required=True),
            F("fee_cents", "cents", default=0, minimum=0),
            F("travel_km", "int", default=0, minimum=0),
            F("confirmed_on", "date"),
            F("decline_reason"),
        ),
        statuses=("offered", "confirmed", "declined", "completed", "no-show"),
        domain_managed=True,
        unique=(("fixture_id", "assignment_role"),),
        label_field="assignment_role",
    )
)

register(
    Entity(
        "discipline-case",
        fields=(
            ref("player_id", "player"),
            ref("team_id", "team"),
            ref("fixture_id", "fixture"),
            choice("offence", ("violent-conduct", "abusive-language", "spitting",
                               "denying-goal-chance", "second-yellow", "dissent",
                               "ineligible-player", "crowd-trouble", "other"),
                   required=True),
            req("reported_on", "date"),
            F("description"),
            F("hearing_on", "date"),
            F("points_deducted", "int", default=0, minimum=0, maximum=30),
            F("fine_cents", "cents", default=0, minimum=0),
            F("decision_notes"),
        ),
        statuses=("reported", "charged", "hearing", "decided", "appealed", "dismissed"),
        domain_managed=True,
        label_field="offence",
    )
)

register(
    Entity(
        "suspension",
        fields=(
            ref("player_id", "player", required=True),
            ref("case_id", "discipline-case"),
            req("starts_on", "date"),
            F("ends_on", "date"),
            F("matches_banned", "int", default=1, minimum=0, maximum=100),
            derived("matches_served"),
            F("reason"),
        ),
        statuses=("active", "served", "lifted", "expired"),
        domain_managed=True,
        label_field="starts_on",
    )
)

register(
    Entity(
        "appeal",
        fields=(
            ref("case_id", "discipline-case", required=True),
            req("lodged_on", "date"),
            req("grounds"),
            F("hearing_on", "date"),
            F("outcome_notes"),
            F("fee_cents", "cents", default=0, minimum=0),
        ),
        statuses=("lodged", "hearing", "upheld", "rejected", "withdrawn"),
        domain_managed=True,
        label_field="lodged_on",
    )
)

register(
    Entity(
        "medical-clearance",
        fields=(
            ref("player_id", "player", required=True),
            req("cleared_on", "date"),
            req("expires_on", "date"),
            F("provider"),
            choice("clearance_type", ("full", "restricted", "return-to-play"),
                   default="full"),
            F("restrictions"),
        ),
        statuses=("valid", "expired", "revoked"),
        label_field="cleared_on",
    )
)

register(
    Entity(
        "transfer",
        fields=(
            ref("player_id", "player", required=True),
            ref("from_team_id", "team", required=True),
            ref("to_team_id", "team", required=True),
            ref("season_id", "season", required=True),
            req("requested_on", "date"),
            F("effective_on", "date"),
            F("fee_cents", "cents", default=0, minimum=0),
            F("reason"),
        ),
        statuses=("requested", "approved", "rejected", "completed", "cancelled"),
        domain_managed=True,
        label_field="requested_on",
    )
)
