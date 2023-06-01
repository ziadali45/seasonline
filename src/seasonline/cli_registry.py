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


DOMAIN_VERBS: tuple[Verb, ...] = (
    Verb("player register", "Register a player with a team (eligibility checked)",
         args=(req("player_id", "int"), req("team_id", "int"),
               req("registered_on", "date"), A("shirt_number", "int"),
               A("consent_recorded", "bool")), handler="player_register"),
    Verb("registration decide", "Approve or reject a pending registration",
         role="supervisor",
         args=(req("registration_id", "int"), A("approve", "bool", default=True),
               A("reason")), handler="registration_decide"),
    Verb("registration release", "Release an approved registration",
         args=(req("registration_id", "int"), req("reason")),
         handler="registration_release"),
    Verb("player eligibility", "List eligibility blockers for a registration",
         args=(req("player_id", "int"), req("team_id", "int"), req("on", "date")),
         handler="player_eligibility"),
    Verb("team squad", "Approved squad with ages at season start",
         args=(req("team_id", "int"), req("season_id", "int")), handler="team_squad"),
    Verb("team roster-status", "Roster counts against division limits",
         args=(req("team_id", "int"), req("season_id", "int")),
         handler="team_roster_status"),
    Verb("fixture schedule", "Schedule a fixture with conflict checks",
         args=(req("division_id", "int"), req("home_team_id", "int"),
               req("away_team_id", "int"), req("round_number", "int"),
               req("scheduled_on", "date"), req("kickoff_at", "time"),
               A("venue_id", "int"), A("pitch", "int", default=1)),
         handler="fixture_schedule"),
    Verb("fixture conflicts", "List conflicts for a proposed fixture",
         args=(req("division_id", "int"), req("home_team_id", "int"),
               req("away_team_id", "int"), req("scheduled_on", "date"),
               req("kickoff_at", "time"), A("venue_id", "int"),
               A("pitch", "int", default=1)), handler="fixture_conflicts"),
    Verb("division round-robin", "Generate a round-robin calendar",
         role="supervisor",
         args=(req("division_id", "int"), req("first_round_on", "date"),
               req("kickoff_at", "time"), A("double", "bool"),
               A("venue_id", "int"), A("round_gap_days", "int", default=7)),
         handler="division_round_robin"),
    Verb("fixture postpone", "Postpone a scheduled fixture",
         args=(req("fixture_id", "int"), req("reason")), handler="fixture_postpone"),
    Verb("fixture reschedule", "Move a fixture with conflict checks",
         args=(req("fixture_id", "int"), req("scheduled_on", "date"),
               req("kickoff_at", "time"), A("venue_id", "int"), A("pitch", "int")),
         handler="fixture_reschedule"),
    Verb("fixture cancel", "Cancel a fixture",
         role="supervisor",
         args=(req("fixture_id", "int"), req("reason")), handler="fixture_cancel"),
    Verb("result record", "Record a played result",
         args=(req("fixture_id", "int"), req("home_score", "int"),
               req("away_score", "int"), req("recorded_on", "date"),
               A("attendance", "int"), A("home_half_score", "int"),
               A("away_half_score", "int"), A("notes")), handler="result_record"),
    Verb("match-event record", "Record a goal/card/substitution event",
         args=(req("fixture_id", "int"), req("team_id", "int"),
               req("event_type"), req("minute", "int"), A("player_id", "int"),
               A("detail")), handler="event_record"),
    Verb("result verify", "Verify a recorded or disputed result",
         role="supervisor", args=(req("result_id", "int"),), handler="result_verify"),
    Verb("result dispute", "Dispute a result (still counts until voided)",
         args=(req("result_id", "int"), req("reason")), handler="result_dispute"),
    Verb("result void", "Void a result and return fixture to scheduled",
         role="supervisor",
         args=(req("result_id", "int"), req("reason")), handler="result_void"),
    Verb("fixture forfeit", "Forfeit a fixture at the season forfeit score",
         role="supervisor",
         args=(req("fixture_id", "int"), req("forfeiting_team_id", "int"),
               req("recorded_on", "date"), req("reason")), handler="fixture_forfeit"),
    Verb("fixture abandon", "Abandon a fixture without a result",
         role="supervisor",
         args=(req("fixture_id", "int"), req("reason")), handler="fixture_abandon"),
    Verb("standings", "Live league table with tiebreak chain",
         args=(req("division_id", "int"), req("as_of", "date")), handler="standings"),
    Verb("team form", "Recent results for a team",
         args=(req("team_id", "int"), req("as_of", "date"),
               A("limit", "int", default=5)), handler="team_form"),
    Verb("case report", "Report a discipline case",
         args=(req("offence"), req("reported_on", "date"), A("player_id", "int"),
               A("team_id", "int"), A("fixture_id", "int"), A("description")),
         handler="case_report"),
    Verb("case charge", "Charge a reported case",
         role="supervisor",
         args=(req("case_id", "int"), A("hearing_on", "date")), handler="case_charge"),
    Verb("case decide", "Decide a case: ban, fine, points deduction",
         role="supervisor",
         args=(req("case_id", "int"), req("decided_on", "date"),
               A("matches_banned", "int"), A("fine", "cents", default=0),
               A("points_deducted", "int", default=0), A("notes")),
         handler="case_decide"),
    Verb("case dismiss", "Dismiss a discipline case",
         role="supervisor",
         args=(req("case_id", "int"), req("reason")), handler="case_dismiss"),
    Verb("appeal lodge", "Lodge an appeal against a decided case",
         args=(req("case_id", "int"), req("lodged_on", "date"), req("grounds"),
               A("fee", "cents", default=0)), handler="appeal_lodge"),
    Verb("appeal decide", "Decide an appeal; upholding lifts sanctions",
         role="admin",
         args=(req("appeal_id", "int"), A("uphold", "bool", default=True), A("notes")),
         handler="appeal_decide"),
    Verb("suspension refresh", "Mark suspensions served by played fixtures",
         args=(req("as_of", "date"),), handler="suspension_refresh"),
    Verb("player banned", "Check whether a player is banned on a date",
         args=(req("player_id", "int"), req("on", "date")), handler="player_banned"),
    Verb("invoice create", "Create a draft invoice",
         args=(req("season_id", "int"), req("issued_on", "date"),
               req("description"), A("team_id", "int"), A("player_id", "int"),
               A("due_on", "date"), A("fee_schedule_id", "int")),
         handler="invoice_create"),
    Verb("invoice add-line", "Add a line to a draft/issued invoice",
         args=(req("invoice_id", "int"), req("description"),
               req("quantity", "int"), req("unit", "cents")),
         handler="invoice_add_line"),
    Verb("invoice issue", "Issue a draft invoice",
         args=(req("invoice_id", "int"), req("as_of", "date")), handler="invoice_issue"),
    Verb("fees generate", "Invoice every active team under a fee schedule",
         role="supervisor",
         args=(req("fee_schedule_id", "int"), req("issued_on", "date")),
         handler="fees_generate"),
    Verb("payment record", "Record and allocate a payment (FIFO)",
         args=(req("received_on", "date"), req("amount", "cents"),
               A("team_id", "int"), A("player_id", "int"), A("invoice_id", "int"),
               A("method", default="bank-transfer"), A("reference")),
         handler="payment_record"),
    Verb("payment allocate", "Allocate a payment's remaining balance",
         args=(req("payment_id", "int"), req("as_of", "date"), A("invoice_id", "int")),
         handler="payment_allocate"),
    Verb("payment reverse", "Reverse a payment and its allocations",
         role="supervisor",
         args=(req("payment_id", "int"), req("reason"), req("as_of", "date")),
         handler="payment_reverse"),
    Verb("credit-note issue", "Issue and apply a credit note",
         role="supervisor",
         args=(req("invoice_id", "int"), req("amount", "cents"),
               req("issued_on", "date"), req("reason")), handler="credit_issue"),
    Verb("invoice void", "Void an unpaid invoice",
         role="supervisor",
         args=(req("invoice_id", "int"), req("reason")), handler="invoice_void"),
    Verb("fees late", "Apply monthly late fees to overdue invoices",
         role="supervisor", args=(req("as_of", "date"),), handler="fees_late"),
    Verb("arrears", "Open overdue balances oldest first",
         args=(req("as_of", "date"),), handler="arrears"),
    Verb("official assign", "Assign an official with conflict checks",
         args=(req("fixture_id", "int"), req("official_id", "int"),
               req("assignment_role"), A("fee", "cents", default=0),
               A("travel_km", "int", default=0)), handler="official_assign"),
    Verb("assignment respond", "Accept or decline an assignment offer",
         args=(req("assignment_id", "int"), req("on", "date"),
               A("accept", "bool", default=True), A("reason")),
         handler="assignment_respond"),
    Verb("assignment complete", "Complete an assignment and price fee+travel",
         args=(req("assignment_id", "int"), A("no_show", "bool")),
         handler="assignment_complete"),
    Verb("official unassigned", "Fixtures with no referee from a date",
         args=(req("division_id", "int"), req("as_of", "date")),
         handler="official_unassigned"),
    Verb("bracket create", "Create a playoff bracket with all slots",
         role="supervisor",
         args=(req("division_id", "int"), req("name"), req("seeds", "int"),
               A("legs", "int", default=1)), handler="bracket_create"),
    Verb("bracket seed", "Seed first round from live standings",
         role="supervisor",
         args=(req("bracket_id", "int"), req("as_of", "date")), handler="bracket_seed"),
    Verb("bracket winner", "Decide a slot and advance the winner",
         args=(req("slot_id", "int"), req("winner_team_id", "int")),
         handler="bracket_winner"),
    Verb("bracket show", "Show bracket slots round by round",
         args=(req("bracket_id", "int"),), handler="bracket_show"),
    Verb("communication send", "Send a communication to its audience",
         role="supervisor",
         args=(req("communication_id", "int"), req("sent_on", "date")),
         handler="communication_send"),
    Verb("transfer request", "Request a player transfer",
         args=(req("player_id", "int"), req("to_team_id", "int"),
               req("requested_on", "date"), A("fee", "cents", default=0), A("reason")),
         handler="transfer_request"),
    Verb("transfer decide", "Approve (completes) or reject a transfer",
         role="supervisor",
         args=(req("transfer_id", "int"), A("approve", "bool", default=True),
               A("effective_on", "date"), A("reason")), handler="transfer_decide"),
    Verb("waitlist offer", "Offer a division place to a waitlist entry",
         role="supervisor",
         args=(req("entry_id", "int"), req("offered_on", "date"),
               A("offer_days", "int", default=7), A("division_capacity", "int")),
         handler="waitlist_offer"),
    Verb("waitlist respond", "Accept or decline a waitlist offer",
         args=(req("entry_id", "int"), req("on", "date"),
               A("accept", "bool", default=True), A("short_name")),
         handler="waitlist_respond"),
    Verb("booking request", "Request a venue pitch booking (conflict checked)",
         args=(req("venue_id", "int"), req("booked_on", "date"),
               req("starts_at", "time"), req("ends_at", "time"),
               A("pitch", "int", default=1), A("purpose"),
               A("cost", "cents", default=0)),
         handler="booking_request"),
    Verb("booking confirm", "Confirm a booking after re-checking conflicts",
         role="supervisor",
         args=(req("booking_id", "int"),), handler="booking_confirm"),
    Verb("booking cancel", "Cancel a requested or confirmed booking",
         args=(req("booking_id", "int"), req("reason")),
         handler="booking_cancel"),
    Verb("document refresh", "Sweep document expiry statuses at a date",
         role="supervisor",
         args=(req("as_of", "date"), A("warn_days", "int", default=30)),
         handler="document_refresh"),
    Verb("clearance record", "Record a medical clearance (supersedes current)",
         args=(req("player_id", "int"), req("cleared_on", "date"),
               req("expires_on", "date"), A("provider"),
               A("clearance_type", default="full"), A("restrictions")),
         handler="clearance_record"),
    Verb("clearance missing", "Approved players without covering clearance",
         args=(req("season_id", "int"), req("as_of", "date")),
         handler="clearance_missing"),
    Verb("award decide", "Award a nominated/shortlisted award to its winner",
         role="supervisor",
         args=(req("award_id", "int"), req("awarded_on", "date"),
               A("player_id", "int"), A("team_id", "int"), A("citation")),
         handler="award_decide"),
    Verb("kit issue", "Issue kit stock to a team (never below zero)",
         args=(req("kit_item_id", "int"), req("quantity", "int")),
         handler="kit_issue"),
    Verb("kit return", "Return kit stock, optionally part damaged",
         args=(req("kit_item_id", "int"), req("quantity", "int"),
               A("damaged", "int", default=0)),
         handler="kit_return"),
    Verb("incident resolve", "Resolve an incident with a recorded resolution",
         args=(req("incident_id", "int"), req("resolution")),
         handler="incident_resolve"),
    Verb("task complete", "Mark an open task done",
         args=(req("task_id", "int"),), handler="task_complete"),
    Verb("task overdue", "Open tasks past due at a date",
         args=(req("as_of", "date"),), handler="task_overdue"),
    Verb("fixture readiness", "Matchday blockers for a fixture",
         args=(req("fixture_id", "int"), req("as_of", "date")),
         handler="fixture_readiness"),
    Verb("fixture confirm", "Confirm a fixture when readiness is clear",
         role="supervisor",
         args=(req("fixture_id", "int"), req("as_of", "date")),
         handler="fixture_confirm"),
    Verb("fees generate-players", "Invoice every approved player under a schedule",
         role="supervisor",
         args=(req("fee_schedule_id", "int"), req("issued_on", "date")),
         handler="fees_generate_players"),
    Verb("division outcomes", "Champion promotion relegation picture",
         args=(req("division_id", "int"), req("as_of", "date")),
         handler="division_outcomes"),
    Verb("integrity check", "Run all integrity checks",
         args=(), handler="integrity_check"),
    Verb("report run", "Run a declared report by name",
         args=(req("name"), A("as_of", "date"), A("division_id", "int"),
               A("season_id", "int"), A("team_id", "int")), handler="report_run"),
    Verb("report list", "List declared reports", args=(), handler="report_list"),
)

ADMIN_VERBS: tuple[Verb, ...] = (
    Verb("init", "Create/migrate the database", handler="init"),
    Verb("health", "Store health and entity counts", handler="health"),
    Verb("metrics serve", "Serve /healthz and /metrics on localhost",
         args=(A("port", "int"),), handler="metrics_serve"),
    Verb("seed-demo", "Seed a small demonstrable league", role="supervisor",
         handler="seed_demo"),
    Verb("export", "Export a JSON bundle", role="supervisor",
         args=(req("path"),), handler="export"),
    Verb("import", "Import a JSON bundle (per-row savepoints)",
         role="supervisor", args=(req("path"),), handler="import"),
    Verb("backup", "Verified database backup", role="supervisor",
         args=(req("path"),), handler="backup"),
    Verb("restore", "Restore a verified backup over the database",
         role="admin", args=(req("path"),), handler="restore"),
    Verb("audit verify", "Verify the audit hash chain", handler="audit_verify"),
    Verb("audit list", "Recent audit rows",
         args=(A("limit", "int", default=50), A("actor_name")), handler="audit_list"),
    Verb("commands", "List every command leaf", handler="commands"),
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


def leaf_count() -> int:
    return len(all_verbs())
