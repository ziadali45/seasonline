"""Verb registry: every CLI leaf declared once with its role gate.

Generic entity verbs derive from specs; domain verbs are declared here with
their argument shape.  The command index, role-gate guard and bound-verb
audit all read this registry, so a verb cannot exist in the CLI but not the
docs, or skip its role gate.
"""

from __future__ import annotations

from dataclasses import dataclass

from seasonline.specs import all_entities

ROLES = ("operator", "supervisor", "admin")
ROLE_RANK = {role: index for index, role in enumerate(ROLES)}


@dataclass(frozen=True)
class Arg:
    name: str
    kind: str = "text"  # text | int | cents | date | time | bool
    required: bool = False
    default: object = None
    help: str = ""


@dataclass(frozen=True)
class Verb:
    name: str  # space-separated leaf, e.g. "fixture schedule"
    summary: str
    role: str = "operator"
    args: tuple[Arg, ...] = ()
    handler: str = ""  # key into cli_handlers.HANDLERS; empty for generic


def A(name: str, kind: str = "text", *, required: bool = False,
      default: object = None, help: str = "") -> Arg:
    return Arg(name=name, kind=kind, required=required, default=default,
               help=help)


def req(name: str, kind: str = "text", *, default: object = None,
        help: str = "") -> Arg:
    return Arg(name=name, kind=kind, required=True, default=default, help=help)

def D(name: str, summary: str, *, role: str = "operator",
      args: tuple[Arg, ...] = (), handler: str = "") -> Verb:
    """Domain/admin verb: handler key derives from the leaf name
    (``fixture schedule`` -> ``fixture_schedule``) unless overridden, so
    the registry and cli_handlers cannot drift by a typo'd key."""
    derived = name.replace(" ", "_").replace("-", "_")
    return Verb(name=name, summary=summary, role=role, args=args,
                handler=handler or derived)


DOMAIN_VERBS: tuple[Verb, ...] = (
    D("player register", "Register a player with a team (eligibility checked)",
         args=(req("player_id", "int"), req("team_id", "int"),
               req("registered_on", "date"), A("shirt_number", "int"),
               A("consent_recorded", "bool"))),
    D("registration decide", "Approve or reject a pending registration",
         role="supervisor", args=(req("registration_id", "int"), A("approve", "bool", default=True),
               A("reason"))),
    D("registration release", "Release an approved registration",
         args=(req("registration_id", "int"), req("reason"))),
    D("player eligibility", "List eligibility blockers for a registration",
         args=(req("player_id", "int"), req("team_id", "int"), req("on", "date"))),
    D("team squad", "Approved squad with ages at season start",
         args=(req("team_id", "int"), req("season_id", "int"))),
    D("team roster-status", "Roster counts against division limits",
         args=(req("team_id", "int"), req("season_id", "int"))),
    D("fixture schedule", "Schedule a fixture with conflict checks",
         args=(req("division_id", "int"), req("home_team_id", "int"),
               req("away_team_id", "int"), req("round_number", "int"),
               req("scheduled_on", "date"), req("kickoff_at", "time"),
               A("venue_id", "int"), A("pitch", "int", default=1),
               A("min_rest_hours", "int", default=0),
               A("allow_double_header", "bool"))),
    D("fixture conflicts", "List conflicts for a proposed fixture",
         args=(req("division_id", "int"), req("home_team_id", "int"),
               req("away_team_id", "int"), req("scheduled_on", "date"),
               req("kickoff_at", "time"), A("venue_id", "int"),
               A("pitch", "int", default=1),
               A("min_rest_hours", "int", default=0),
               A("allow_double_header", "bool"))),
    D("venue availability", "Venue pitch availability with blockers",
         args=(req("venue_id", "int"), req("on", "date"),
               req("kickoff_at", "time"), A("minutes", "int", default=120),
               A("pitch", "int", default=1))),
    D("season phase", "Season phase, targets and guard blockers",
         args=(req("season_id", "int"), req("as_of", "date"))),
    D("season advance", "Advance a season one guarded phase",
         role="supervisor", args=(req("season_id", "int"), req("as_of", "date"),
               A("target"), A("reason"))),
    D("season timeline", "Audited phase history of a season",
         args=(req("season_id", "int"),)),
    D("season archive", "Archive a season when guards pass",
         role="supervisor", args=(req("season_id", "int"), req("as_of", "date"),
               A("reason"))),
    D("division round-robin", "Generate a round-robin calendar",
         role="supervisor", args=(req("division_id", "int"), req("first_round_on", "date"),
               req("kickoff_at", "time"), A("double", "bool"),
               A("venue_id", "int"), A("round_gap_days", "int", default=7),
               A("mirror_venues", "bool"))),
    D("division calendar-plan", "Preview mirrored calendar, no writes",
         args=(req("division_id", "int"), req("first_round_on", "date"),
               req("kickoff_at", "time"),
               A("round_gap_days", "int", default=7))),
    D("fixture postpone", "Postpone a scheduled fixture",
         args=(req("fixture_id", "int"), req("reason"))),
    D("fixture reschedule", "Move a fixture with conflict checks",
         args=(req("fixture_id", "int"), req("scheduled_on", "date"),
               req("kickoff_at", "time"), A("venue_id", "int"), A("pitch", "int"),
               A("min_rest_hours", "int", default=0),
               A("allow_double_header", "bool"))),
    D("fixture reschedule-plan", "Preview a move: blockers and audience",
         args=(req("fixture_id", "int"), req("scheduled_on", "date"),
               req("kickoff_at", "time"), A("venue_id", "int"), A("pitch", "int"),
               A("min_rest_hours", "int", default=0))),
    D("fixture cancel", "Cancel a fixture",
         role="supervisor", args=(req("fixture_id", "int"), req("reason"))),
    D("result record", "Record a played result",
         args=(req("fixture_id", "int"), req("home_score", "int"),
               req("away_score", "int"), req("recorded_on", "date"),
               A("attendance", "int"), A("home_half_score", "int"),
               A("away_half_score", "int"), A("notes"))),
    D("match-event record", "Record a goal/card/substitution event",
         args=(req("fixture_id", "int"), req("team_id", "int"),
               req("event_type"), req("minute", "int"), A("player_id", "int"),
               A("detail")), handler="event_record"),
    D("result verify", "Verify a recorded or disputed result",
         role="supervisor", args=(req("result_id", "int"),)),
    D("result dispute", "Dispute a result (still counts until voided)",
         args=(req("result_id", "int"), req("reason"))),
    D("result void", "Void a result and return fixture to scheduled",
         role="supervisor", args=(req("result_id", "int"), req("reason"))),
    D("fixture forfeit", "Forfeit a fixture at the season forfeit score",
         role="supervisor", args=(req("fixture_id", "int"), req("forfeiting_team_id", "int"),
               req("recorded_on", "date"), req("reason"))),
    D("fixture abandon", "Abandon a fixture without a result",
         role="supervisor", args=(req("fixture_id", "int"), req("reason"))),
    D("standings", "Live league table with tiebreak chain",
         args=(req("division_id", "int"), req("as_of", "date"))),
    D("team form", "Recent results for a team",
         args=(req("team_id", "int"), req("as_of", "date"),
               A("limit", "int", default=5))),
    D("case report", "Report a discipline case",
         args=(req("offence"), req("reported_on", "date"), A("player_id", "int"),
               A("team_id", "int"), A("fixture_id", "int"), A("description"))),
    D("case charge", "Charge a reported case",
         role="supervisor", args=(req("case_id", "int"), A("hearing_on", "date"))),
    D("case decide", "Decide a case: ban, fine, points deduction",
         role="supervisor", args=(req("case_id", "int"), req("decided_on", "date"),
               A("matches_banned", "int"), A("fine", "cents", default=0),
               A("points_deducted", "int", default=0), A("notes"))),
    D("case dismiss", "Dismiss a discipline case",
         role="supervisor", args=(req("case_id", "int"), req("reason"))),
    D("case card-totals", "Yellow/red totals per player in a season",
         args=(req("season_id", "int"),)),
    D("case tariff", "Published sanction tariff quote for an offence",
         args=(req("offence"), A("prior_count", "int", default=0),
               A("aggravating_bp", "int", default=0),
               A("mitigating_bp", "int", default=0))),
    D("appeal lodge", "Lodge an appeal against a decided case",
         args=(req("case_id", "int"), req("lodged_on", "date"), req("grounds"),
               A("fee", "cents", default=0))),
    D("appeal decide", "Decide an appeal; upholding lifts sanctions",
         role="admin", args=(req("appeal_id", "int"),
               A("uphold", "bool", default=True), A("notes"))),
    D("suspension refresh", "Mark suspensions served by played fixtures",
         args=(req("as_of", "date"),)),
    D("player banned", "Check whether a player is banned on a date",
         args=(req("player_id", "int"), req("on", "date"))),
    D("invoice create", "Create a draft invoice",
         args=(req("season_id", "int"), req("issued_on", "date"),
               req("description"), A("team_id", "int"), A("player_id", "int"),
               A("due_on", "date"), A("fee_schedule_id", "int"))),
    D("invoice add-line", "Add a line to a draft/issued invoice",
         args=(req("invoice_id", "int"), req("description"),
               req("quantity", "int"), req("unit", "cents"))),
    D("invoice issue", "Issue a draft invoice",
         args=(req("invoice_id", "int"), req("as_of", "date"))),
    D("invoice instalment-plan", "Preview an exact split of the balance",
         args=(req("invoice_id", "int"), req("count", "int"),
               req("first_due", "date"), A("cadence", default="monthly"),
               A("first_uplift", "cents", default=0))),
    D("fees generate", "Invoice every active team under a fee schedule",
         role="supervisor", args=(req("fee_schedule_id", "int"), req("issued_on", "date"))),
    D("payment record", "Record and allocate a payment (FIFO)",
         args=(req("received_on", "date"), req("amount", "cents"),
               A("team_id", "int"), A("player_id", "int"), A("invoice_id", "int"),
               A("method", default="bank-transfer"), A("reference"))),
    D("payment allocate", "Allocate a payment's remaining balance",
         args=(req("payment_id", "int"), req("as_of", "date"), A("invoice_id", "int"))),
    D("payment reverse", "Reverse a payment and its allocations",
         role="supervisor", args=(req("payment_id", "int"), req("reason"), req("as_of", "date"))),
    D("credit-note issue", "Issue and apply a credit note",
         role="supervisor", args=(req("invoice_id", "int"), req("amount", "cents"),
               req("issued_on", "date"), req("reason")), handler="credit_issue"),
    D("invoice void", "Void an unpaid invoice",
         role="supervisor", args=(req("invoice_id", "int"), req("reason"))),
    D("fees late", "Apply monthly late fees to overdue invoices",
         role="supervisor", args=(req("as_of", "date"),)),
    D("arrears", "Open overdue balances oldest first",
         args=(req("as_of", "date"),)),
    D("official assign", "Assign an official with conflict checks",
         args=(req("fixture_id", "int"), req("official_id", "int"),
               req("assignment_role"), A("fee", "cents", default=0),
               A("travel_km", "int", default=0),
               A("max_matches_per_day", "int", default=2))),
    D("official eligibility", "Appointment eligibility with blockers",
         args=(req("fixture_id", "int"), req("official_id", "int"),
               req("assignment_role"),
               A("max_matches_per_day", "int", default=2))),
    D("assignment respond", "Accept or decline an assignment offer",
         args=(req("assignment_id", "int"), req("on", "date"),
               A("accept", "bool", default=True), A("reason"))),
    D("assignment complete", "Complete an assignment and price fee+travel",
         args=(req("assignment_id", "int"), A("no_show", "bool"))),
    D("official unassigned", "Fixtures with no referee from a date",
         args=(req("division_id", "int"), req("as_of", "date"))),
    D("bracket create", "Create a playoff bracket with all slots",
         role="supervisor", args=(req("division_id", "int"), req("name"), req("seeds", "int"),
               A("legs", "int", default=1))),
    D("bracket seed", "Seed first round from live standings",
         role="supervisor", args=(req("bracket_id", "int"), req("as_of", "date"))),
    D("bracket winner", "Decide a slot and advance the winner",
         args=(req("slot_id", "int"), req("winner_team_id", "int"))),
    D("bracket show", "Show bracket slots round by round",
         args=(req("bracket_id", "int"),)),
    D("bracket aggregate", "Decide a one- or two-leg tie by the ladder",
         args=(req("team_a"), req("team_b"), req("first_leg_a_goals", "int"),
               req("first_leg_b_goals", "int"),
               A("second_leg_a_goals", "int"), A("second_leg_b_goals", "int"),
               A("away_goals", "bool", default=True),
               A("extra_time_a_goals", "int"), A("extra_time_b_goals", "int"),
               A("penalties_a_goals", "int"),
               A("penalties_b_goals", "int"))),
    D("communication send", "Send a communication to its audience",
         role="supervisor", args=(req("communication_id", "int"), req("sent_on", "date"))),
    D("transfer request", "Request a player transfer",
         args=(req("player_id", "int"), req("to_team_id", "int"),
               req("requested_on", "date"), A("fee", "cents", default=0), A("reason"))),
    D("transfer decide", "Approve (completes) or reject a transfer",
         role="supervisor", args=(req("transfer_id", "int"), A("approve", "bool", default=True),
               A("effective_on", "date"), A("reason"))),
    D("waitlist offer", "Offer a division place to a waitlist entry",
         role="supervisor", args=(req("entry_id", "int"), req("offered_on", "date"),
               A("offer_days", "int", default=7), A("division_capacity", "int"))),
    D("waitlist respond", "Accept or decline a waitlist offer",
         args=(req("entry_id", "int"), req("on", "date"),
               A("accept", "bool", default=True), A("short_name"))),
    D("booking request", "Request a venue pitch booking (conflict checked)",
         args=(req("venue_id", "int"), req("booked_on", "date"),
               req("starts_at", "time"), req("ends_at", "time"),
               A("pitch", "int", default=1), A("purpose"),
               A("cost", "cents", default=0))),
    D("booking confirm", "Confirm a booking after re-checking conflicts",
         role="supervisor", args=(req("booking_id", "int"),)),
    D("booking cancel", "Cancel a requested or confirmed booking",
         args=(req("booking_id", "int"), req("reason"))),
    D("document refresh", "Sweep document expiry statuses at a date",
         role="supervisor", args=(req("as_of", "date"), A("warn_days", "int", default=30))),
    D("clearance record", "Record a medical clearance (supersedes current)",
         args=(req("player_id", "int"), req("cleared_on", "date"),
               req("expires_on", "date"), A("provider"),
               A("clearance_type", default="full"), A("restrictions"))),
    D("clearance missing", "Approved players without covering clearance",
         args=(req("season_id", "int"), req("as_of", "date"))),
    D("clearance revoke", "Revoke a valid medical clearance",
         role="supervisor", args=(req("clearance_id", "int"), req("reason"))),
    D("award shortlist", "Shortlist a nominated award",
         role="supervisor", args=(req("award_id", "int"),)),
    D("award decide", "Award a nominated/shortlisted award to its winner",
         role="supervisor", args=(req("award_id", "int"), req("awarded_on", "date"),
               A("player_id", "int"), A("team_id", "int"), A("citation"))),
    D("kit issue", "Issue kit stock to a team (never below zero)",
         args=(req("kit_item_id", "int"), req("quantity", "int"))),
    D("kit return", "Return kit stock, optionally part damaged",
         args=(req("kit_item_id", "int"), req("quantity", "int"),
               A("damaged", "int", default=0))),
    D("incident resolve", "Resolve an incident with a recorded resolution",
         args=(req("incident_id", "int"), req("resolution"))),
    D("task complete", "Mark an open task done",
         args=(req("task_id", "int"),)),
    D("task overdue", "Open tasks past due at a date",
         args=(req("as_of", "date"),)),
    D("fixture readiness", "Matchday blockers for a fixture",
         args=(req("fixture_id", "int"), req("as_of", "date"))),
    D("fixture confirm", "Confirm a fixture when readiness is clear",
         role="supervisor", args=(req("fixture_id", "int"), req("as_of", "date"))),
    D("fees generate-players", "Invoice every approved player under a schedule",
         role="supervisor", args=(req("fee_schedule_id", "int"), req("issued_on", "date"))),
    D("division outcomes", "Champion promotion relegation picture",
         args=(req("division_id", "int"), req("as_of", "date"))),
    D("division projection", "Points ranges, certainty and magic numbers",
         args=(req("division_id", "int"), req("as_of", "date"),
               req("top_n", "int"))),
    D("official statement", "Season fees and travel owed to an official",
         args=(req("official_id", "int"), req("season_id", "int"))),
    D("team statement", "Season ledger for one team",
         args=(req("team_id", "int"), req("season_id", "int"),
               req("as_of", "date"))),
    D("team analytics", "Team season summary: playing, discipline, money",
         args=(req("team_id", "int"), req("season_id", "int"))),
    D("player analytics", "Player season summary: events, clearance, money",
         args=(req("player_id", "int"), req("season_id", "int"),
               req("as_of", "date"))),
    D("division analytics", "Division completion, scoring and coverage",
         args=(req("division_id", "int"), req("as_of", "date"))),
    D("venue analytics", "Venue hosting load and booking income",
         args=(req("venue_id", "int"), req("season_id", "int"))),
    D("league health", "Operational backlog across the league",
         args=(req("as_of", "date"),)),
    D("integrity reconcile", "Derived-total drift report, optional repair",
         role="supervisor", args=(A("repair", "bool"),)),
    D("integrity check", "Run all integrity checks",
         ),
    D("report run", "Run a declared report by name",
         args=(req("name"), A("as_of", "date"), A("division_id", "int"),
               A("season_id", "int"), A("team_id", "int"))),
    D("report list", "List declared reports"),
)

ADMIN_VERBS: tuple[Verb, ...] = (
    D("init", "Create/migrate the database"),
    D("health", "Store health and entity counts"),
    D("metrics serve", "Serve /healthz and /metrics on localhost",
         args=(A("port", "int"),)),
    D("seed-demo", "Seed a small demonstrable league", role="supervisor",),
    D("export", "Export a JSON bundle", role="supervisor",
         args=(req("path"),)),
    D("import", "Import a JSON bundle (per-row savepoints)",
         role="supervisor", args=(req("path"),)),
    D("backup", "Verified database backup", role="supervisor",
         args=(req("path"),)),
    D("restore", "Restore a verified backup over the database",
         role="admin", args=(req("path"),)),
    D("audit verify", "Verify the audit hash chain"),
    D("audit list", "Recent audit rows",
         args=(A("limit", "int", default=50), A("actor_name"))),
    D("commands", "List every command leaf"),
)


def generic_verbs() -> tuple[Verb, ...]:
    verbs: list[Verb] = []
    for spec in all_entities():
        verbs.append(Verb(f"{spec.name} add", f"Create a {spec.name}"))
        verbs.append(Verb(f"{spec.name} list", f"List {spec.name} rows"))
        verbs.append(Verb(f"{spec.name} show", f"Show one {spec.name}"))
        verbs.append(Verb(f"{spec.name} update", f"Update a {spec.name}"))
        verbs.append(Verb(f"{spec.name} transition",
                          f"Move a {spec.name} through its lifecycle"))
    return tuple(verbs)


def all_verbs() -> tuple[Verb, ...]:
    return (*ADMIN_VERBS, *generic_verbs(), *DOMAIN_VERBS)

