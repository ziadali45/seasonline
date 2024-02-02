"""Competition structure declarations: leagues down to bracket slots."""

from __future__ import annotations

from seasonline.specs import F, choice, declare, derived, ref, req

declare("league", (
        req("name"), req("code"),
        choice("sport", ("football", "basketball", "hockey", "rugby", "volleyball", "other"),
               default="football"),
        F("country"), F("founded_year", "int", minimum=1800, maximum=2200), F("contact_email"),
        F("notes"),
    ),
    statuses=("active", "suspended", "archived"),
    unique=(("code",),), domain_managed=False
)

declare("season", (
        ref("league_id", "league", required=True), req("name"), req("starts_on", "date"),
        req("ends_on", "date"), req("registration_opens_on", "date"),
        req("registration_closes_on", "date"),
        F("points_win", "int", default=3, minimum=0, maximum=10),
        F("points_draw", "int", default=1, minimum=0, maximum=10),
        F("points_loss", "int", default=0, minimum=0, maximum=10),
        F("forfeit_home_score", "int", default=0, minimum=0),
        F("forfeit_away_score", "int", default=3, minimum=0), derived("fixtures_played"),
        derived("fixtures_total"),
    ),
    statuses=("draft", "registration", "fixtures", "active", "playoffs", "awards",
              "complete", "archived"),
    transitions={"draft": ("registration", "archived"),
        "registration": ("fixtures", "archived"), "fixtures": ("active",),
        "active": ("playoffs", "awards"), "playoffs": ("awards",),
        "awards": ("complete",), "complete": ("archived",), "archived": (),}, label_field="name",
)

declare("division", (
        ref("season_id", "season", required=True), req("name"),
        F("tier", "int", default=1, minimum=1, maximum=20),
        F("min_age", "int", minimum=4, maximum=99), F("max_age", "int", minimum=4, maximum=99),
        F("roster_min", "int", default=5, minimum=1, maximum=60),
        F("roster_max", "int", default=25, minimum=1, maximum=80),
        F("match_minutes", "int", default=90, minimum=10, maximum=300),
        F("turnaround_minutes", "int", default=30, minimum=0, maximum=240),
        F("rest_days", "int", default=2, minimum=0, maximum=30),
        F("promotion_places", "int", default=0, minimum=0, maximum=10),
        F("relegation_places", "int", default=0, minimum=0, maximum=10), derived("team_count"),
    ),
    statuses=("forming", "active", "complete", "archived"),
    transitions={"forming": ("active", "archived"), "active": ("complete",), "complete":
        ("archived",), "archived": (),},
    unique=(("season_id", "name"),), domain_managed=False
)

declare("team", (
        ref("division_id", "division", required=True), req("name"), req("short_name"),
        F("club_name"), F("primary_colour"), F("secondary_colour"), ref("home_venue_id", "venue"),
        F("contact_name"), F("contact_email"),
        F("founded_year", "int", minimum=1800, maximum=2200), derived("registered_players"),
        derived("points"),
    ),
    statuses=("forming", "active", "suspended", "withdrawn", "archived"),
    transitions={"forming": ("active", "withdrawn"), "active": ("suspended", "withdrawn",
        "archived"), "suspended": ("active", "withdrawn"), "withdrawn": ("archived",), "archived":
        (),},
    unique=(("division_id", "name"), ("division_id", "short_name")), domain_managed=False
)

declare("venue", (
        req("name"), F("address"), F("city"), F("surface"), F("capacity", "int", minimum=0),
        F("pitches", "int", default=1, minimum=1, maximum=50),
        F("floodlights", "bool", default=False), F("opens_at", "time"), F("closes_at", "time"),
        F("contact_name"), F("contact_email"), derived("fixtures_hosted"),
    ),
    statuses=("active", "maintenance", "closed", "archived"),
    transitions={"active": ("maintenance", "closed", "archived"), "maintenance": ("active",
        "closed"), "closed": ("active", "archived"), "archived": (),},
    unique=(("name", "city"),), domain_managed=False
)

declare("fixture", (
        ref("division_id", "division", required=True), ref("home_team_id", "team", required=True),
        ref("away_team_id", "team", required=True), ref("venue_id", "venue"),
        req("round_number", "int", minimum=1, maximum=200), req("scheduled_on", "date"),
        req("kickoff_at", "time"), F("pitch", "int", default=1, minimum=1, maximum=50),
        derived("home_score"), derived("away_score"), F("postponed_reason"),
        F("originally_on", "date"),
    ),
    statuses=(
        "scheduled", "confirmed", "played", "postponed",
        "forfeited", "cancelled", "abandoned",
    ), label_field="scheduled_on",
)

declare("result", (
        ref("fixture_id", "fixture", required=True),
        req("home_score", "int", minimum=0, maximum=999),
        req("away_score", "int", minimum=0, maximum=999),
        F("home_half_score", "int", minimum=0, maximum=999),
        F("away_half_score", "int", minimum=0, maximum=999), F("attendance", "int", minimum=0),
        F("recorded_on", "date", required=True), F("notes"),
    ),
    statuses=("recorded", "verified", "disputed", "void"),
    unique=(("fixture_id",),), label_field="recorded_on",
)

declare("match-event", (
        ref("fixture_id", "fixture", required=True), ref("team_id", "team", required=True),
        ref("player_id", "player"),
        choice("event_type", ("goal", "own-goal", "penalty", "yellow-card",
                              "red-card", "substitution", "injury"), required=True),
        req("minute", "int", minimum=0, maximum=300), F("detail"),
    ),
    statuses=("recorded", "corrected", "void"), label_field="event_type",
)

declare("team-sheet", (
        ref("fixture_id", "fixture", required=True), ref("team_id", "team", required=True),
        req("submitted_on", "date"), F("formation"),
        ref("captain_player_id", "player"),
        req("starters"), F("substitutes"), F("notes"),
    ),
    statuses=("submitted", "locked", "withdrawn"),
    transitions={"submitted": ("locked", "withdrawn"),
                 "locked": ("withdrawn",), "withdrawn": ("submitted",)},
    unique=(("fixture_id", "team_id"),), label_field="submitted_on",
)

declare("playoff-bracket", (
        ref("division_id", "division", required=True), req("name"),
        F("seeds", "int", default=8, minimum=2, maximum=64),
        F("legs", "int", default=1, minimum=1, maximum=2),
        F("away_goals_rule", "bool", default=False), derived("slots_filled"),
        derived("slots_total"),
    ),
    statuses=("draft", "seeded", "active", "complete", "archived"),
    unique=(("division_id", "name"),),
)

declare("bracket-slot", (
        ref("bracket_id", "playoff-bracket", required=True), req("round_name"),
        req("slot_number", "int", minimum=1, maximum=64),
        F("home_seed", "int", minimum=1, maximum=64), F("away_seed", "int", minimum=1, maximum=64),
        ref("home_team_id", "team"), ref("away_team_id", "team"), ref("fixture_id", "fixture"),
        ref("winner_team_id", "team"),
    ),
    statuses=("empty", "seeded", "scheduled", "decided", "bye"),
    unique=(("bracket_id", "round_name", "slot_number"),), label_field="round_name",
)
