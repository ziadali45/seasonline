"""Competition structure declarations: leagues down to bracket slots."""

from __future__ import annotations

from seasonline.specs import F, Entity, choice, derived, ref, register, req

register(
    Entity(
        "league",
        fields=(
            req("name"),
            req("code"),
            choice("sport", ("football", "basketball", "hockey", "rugby", "volleyball", "other"),
                   default="football"),
            F("country"),
            F("founded_year", "int", minimum=1800, maximum=2200),
            F("contact_email"),
            F("notes"),
        ),
        statuses=("active", "suspended", "archived"),
        unique=(("code",),),
    )
)

register(
    Entity(
        "season",
        fields=(
            ref("league_id", "league", required=True),
            req("name"),
            req("starts_on", "date"),
            req("ends_on", "date"),
            req("registration_opens_on", "date"),
            req("registration_closes_on", "date"),
            F("points_win", "int", default=3, minimum=0, maximum=10),
            F("points_draw", "int", default=1, minimum=0, maximum=10),
            F("points_loss", "int", default=0, minimum=0, maximum=10),
            F("forfeit_home_score", "int", default=0, minimum=0),
            F("forfeit_away_score", "int", default=3, minimum=0),
            derived("fixtures_played"),
            derived("fixtures_total"),
        ),
        statuses=("draft", "registration", "active", "playoffs", "complete", "archived"),
        transitions={
            "draft": ("registration", "archived"),
            "registration": ("active", "archived"),
            "active": ("playoffs", "complete"),
            "playoffs": ("complete",),
            "complete": ("archived",),
            "archived": (),
        },
        label_field="name",
    )
)

register(
    Entity(
        "division",
        fields=(
            ref("season_id", "season", required=True),
            req("name"),
            F("tier", "int", default=1, minimum=1, maximum=20),
            F("min_age", "int", minimum=4, maximum=99),
            F("max_age", "int", minimum=4, maximum=99),
            F("roster_min", "int", default=5, minimum=1, maximum=60),
            F("roster_max", "int", default=25, minimum=1, maximum=80),
            F("match_minutes", "int", default=90, minimum=10, maximum=300),
            F("turnaround_minutes", "int", default=30, minimum=0, maximum=240),
            F("rest_days", "int", default=2, minimum=0, maximum=30),
            F("promotion_places", "int", default=0, minimum=0, maximum=10),
            F("relegation_places", "int", default=0, minimum=0, maximum=10),
            derived("team_count"),
        ),
        statuses=("forming", "active", "complete", "archived"),
        transitions={
            "forming": ("active", "archived"),
            "active": ("complete",),
            "complete": ("archived",),
            "archived": (),
        },
        unique=(("season_id", "name"),),
    )
)

register(
    Entity(
        "team",
        fields=(
            ref("division_id", "division", required=True),
            req("name"),
            req("short_name"),
            F("club_name"),
            F("primary_colour"),
            F("secondary_colour"),
            ref("home_venue_id", "venue"),
            F("contact_name"),
            F("contact_email"),
            F("founded_year", "int", minimum=1800, maximum=2200),
            derived("registered_players"),
            derived("points"),
        ),
        statuses=("forming", "active", "suspended", "withdrawn", "archived"),
        transitions={
            "forming": ("active", "withdrawn"),
            "active": ("suspended", "withdrawn", "archived"),
            "suspended": ("active", "withdrawn"),
            "withdrawn": ("archived",),
            "archived": (),
        },
        unique=(("division_id", "name"), ("division_id", "short_name")),
    )
)

register(
    Entity(
        "venue",
        fields=(
            req("name"),
            F("address"),
            F("city"),
            F("surface"),
            F("capacity", "int", minimum=0),
            F("pitches", "int", default=1, minimum=1, maximum=50),
            F("floodlights", "bool", default=False),
            F("opens_at", "time"),
            F("closes_at", "time"),
            F("contact_name"),
            F("contact_email"),
            derived("fixtures_hosted"),
        ),
        statuses=("active", "maintenance", "closed", "archived"),
        transitions={
            "active": ("maintenance", "closed", "archived"),
            "maintenance": ("active", "closed"),
            "closed": ("active", "archived"),
            "archived": (),
        },
        unique=(("name", "city"),),
    )
)

register(
    Entity(
        "fixture",
        fields=(
            ref("division_id", "division", required=True),
            ref("home_team_id", "team", required=True),
            ref("away_team_id", "team", required=True),
            ref("venue_id", "venue"),
            req("round_number", "int", minimum=1, maximum=200),
            req("scheduled_on", "date"),
            req("kickoff_at", "time"),
            F("pitch", "int", default=1, minimum=1, maximum=50),
            derived("home_score"),
            derived("away_score"),
            F("postponed_reason"),
            F("originally_on", "date"),
        ),
        statuses=(
            "scheduled", "confirmed", "played", "postponed",
            "forfeited", "cancelled", "abandoned",
        ),
        domain_managed=True,
        label_field="scheduled_on",
    )
)

register(
    Entity(
        "result",
        fields=(
            ref("fixture_id", "fixture", required=True),
            req("home_score", "int", minimum=0, maximum=999),
            req("away_score", "int", minimum=0, maximum=999),
            F("home_half_score", "int", minimum=0, maximum=999),
            F("away_half_score", "int", minimum=0, maximum=999),
            F("attendance", "int", minimum=0),
            F("recorded_on", "date", required=True),
            F("notes"),
        ),
        statuses=("recorded", "verified", "disputed", "void"),
        domain_managed=True,
        unique=(("fixture_id",),),
        label_field="recorded_on",
    )
)

register(
    Entity(
        "match-event",
        fields=(
            ref("fixture_id", "fixture", required=True),
            ref("team_id", "team", required=True),
            ref("player_id", "player"),
            choice("event_type", ("goal", "own-goal", "penalty", "yellow-card",
                                  "red-card", "substitution", "injury"), required=True),
            req("minute", "int", minimum=0, maximum=300),
            F("detail"),
        ),
        statuses=("recorded", "corrected", "void"),
        domain_managed=True,
        label_field="event_type",
    )
)

register(
    Entity(
        "playoff-bracket",
        fields=(
            ref("division_id", "division", required=True),
            req("name"),
            F("seeds", "int", default=8, minimum=2, maximum=64),
            F("legs", "int", default=1, minimum=1, maximum=2),
            F("away_goals_rule", "bool", default=False),
            derived("slots_filled"),
            derived("slots_total"),
        ),
        statuses=("draft", "seeded", "active", "complete", "archived"),
        domain_managed=True,
        unique=(("division_id", "name"),),
    )
)

register(
    Entity(
        "bracket-slot",
        fields=(
            ref("bracket_id", "playoff-bracket", required=True),
            req("round_name"),
            req("slot_number", "int", minimum=1, maximum=64),
            F("home_seed", "int", minimum=1, maximum=64),
            F("away_seed", "int", minimum=1, maximum=64),
            ref("home_team_id", "team"),
            ref("away_team_id", "team"),
            ref("fixture_id", "fixture"),
            ref("winner_team_id", "team"),
        ),
        statuses=("empty", "seeded", "scheduled", "decided", "bye"),
        domain_managed=True,
        unique=(("bracket_id", "round_name", "slot_number"),),
        label_field="round_name",
    )
)
