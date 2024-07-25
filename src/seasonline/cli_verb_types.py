"""Verb declaration types and shared argument shapes.

One home for the ``Arg``/``Verb`` records and the ``A``/``req``/``D``
builders every verb table uses, plus the argument tuples several leaves
share verbatim (division-plus-as-of and friends) so a shape change is
one edit, not a sweep through near-identical rows.
"""

from __future__ import annotations

from typing import NamedTuple


class Arg(NamedTuple):
    name: str  # arg name
    kind: str = "text"  # text | int | cents | date | time | bool
    required: bool = False
    default: object = None
    help: str = ""


class Verb(NamedTuple):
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


def S(name: str, summary: str, *, args: tuple[Arg, ...] = (),
      handler: str = "") -> Verb:
    """Supervisor verb: the common role gate without repeating it per row."""
    return D(name, summary, role="supervisor", args=args, handler=handler)


def P(name: str, summary: str, *, role: str = "operator") -> Verb:
    """File-path verb: one required ``--path`` argument, nothing else.

    Export/import/backup/bundle leaves all take exactly that shape; one
    builder keeps the flag spelling (and its requiredness) from drifting
    between the admin table rows that declare them.
    """
    return D(name, summary, role=role, args=(req("path"),))


# Argument shapes shared verbatim by several leaves.
DIVISION_AS_OF = (req("division_id", "int"), req("as_of", "date"))
SEASON_AS_OF = (req("season_id", "int"), req("as_of", "date"))
TEAM_SEASON = (req("team_id", "int"), req("season_id", "int"))
AS_OF = (req("as_of", "date"),)
SCHEDULE_ISSUED = (req("fee_schedule_id", "int"), req("issued_on", "date"))
SEASON_ONLY = (req("season_id", "int"),)
INVOICE_AS_OF = (req("invoice_id", "int"), req("as_of", "date"))
FIXTURE_REASON = (req("fixture_id", "int"), req("reason"))
RESULT_REASON = (req("result_id", "int"), req("reason"))
CASE_REASON = (req("case_id", "int"), req("reason"))
INVOICE_REASON = (req("invoice_id", "int"), req("reason"))
BOOKING_REASON = (req("booking_id", "int"), req("reason"))
AWARD_ONLY = (req("award_id", "int"),)
FIXTURE_AS_OF = (req("fixture_id", "int"), req("as_of", "date"))
PLAYER_ON = (req("player_id", "int"), req("on", "date"))
DIVISION_ON = (req("division_id", "int"), req("on", "date"))
TEAM_AS_OF = (req("team_id", "int"), req("as_of", "date"))
REST_TAIL = (A("min_rest_hours", "int", default=0),
             A("allow_double_header", "bool"))
VENUE_REST_TAIL = (A("venue_id", "int"), A("pitch", "int", default=1),
                   *REST_TAIL)
PLAYER_TEAM = (req("player_id", "int"), req("team_id", "int"))
FIXTURE_OFFICIAL = (req("fixture_id", "int"), req("official_id", "int"))
FIXTURE_TEAM = (req("fixture_id", "int"), req("team_id", "int"))
DIVISION_TEAMS = (req("division_id", "int"), req("home_team_id", "int"),
                  req("away_team_id", "int"))
PLAYER_TO_TEAM = (req("player_id", "int"), req("to_team_id", "int"))
WORKING_DAYS = A("working_days", "int", default=5)
MAX_MATCHES = A("max_matches_per_day", "int", default=2)
DIVISION_CAPACITY = A("division_capacity", "int")


def _only(field: str) -> tuple[Arg, ...]:
    """One required integer id argument, nothing else."""
    return (req(field, "int"),)


def _with_reason(field: str) -> tuple[Arg, ...]:
    """Required id plus the recorded reason destructive verbs demand."""
    return (req(field, "int"), req("reason"))


def _dated(field: str, date_field: str) -> tuple[Arg, ...]:
    """Required id judged at one required date argument."""
    return (req(field, "int"), req(date_field, "date"))


def _pair(first: str, second: str) -> tuple[Arg, ...]:
    """Two required integer id arguments in declaration order."""
    return (req(first, "int"), req(second, "int"))


BRACKET_ONLY = _only("bracket_id")
BRACKET_AS_OF = _dated("bracket_id", "as_of")
BRACKET_HELD = (*_dated("bracket_id", "held_on"),
                A("venue_id", "int"), A("notes"))
CEREMONY_ONLY = _only("ceremony_id")
CEREMONY_REASON = _with_reason("ceremony_id")
CEREMONY_RESCHEDULE = (*_dated("ceremony_id", "held_on"),
                       A("venue_id", "int"))
SHEET_ONLY = _only("sheet_id")
SHEET_REASON = _with_reason("sheet_id")
REGISTRATION_REASON = _with_reason("registration_id")
SUSPENSION_AS_OF = (req("suspension_id", "int"), req("as_of", "date"))
FIXTURE_CASCADE = (req("fixture_id", "int"),
                   A("horizon_days", "int", default=14),
                   A("apply", "bool"))
OFFICIAL_ON = (req("official_id", "int"), req("on", "date"),
               A("window_days", "int", default=7))
VENUE_ON = (req("venue_id", "int"), req("on", "date"),
            A("turnaround_minutes", "int", default=30))
APPEAL_WITHDRAW = (req("appeal_id", "int"),
                   req("withdrawn_on", "date"), req("reason"))
REGISTRATION_REINSTATE = (req("registration_id", "int"),
                          req("reinstated_on", "date"), req("reason"))
RESULT_ONLY = _only("result_id")
RESULT_AS_OF = _dated("result_id", "as_of")
BOOKING_ONLY = _only("booking_id")
TASK_ONLY = _only("task_id")
CLEARANCE_REASON = _with_reason("clearance_id")
KIT_QUANTITY = _pair("kit_item_id", "quantity")
PLAYER_SEASON = _pair("player_id", "season_id")
OFFICIAL_SEASON = _pair("official_id", "season_id")
VENUE_SEASON = _pair("venue_id", "season_id")
SEASON_ON = _dated("season_id", "on")
SLOT_ONLY = _only("slot_id")
COMMUNICATION_SENT = _dated("communication_id", "sent_on")
COMMUNICATION_AS_OF = _dated("communication_id", "as_of")
TRANSFER_ONLY = _only("transfer_id")
ENTRY_OFFERED = _dated("entry_id", "offered_on")
ENTRY_ON = _dated("entry_id", "on")
AWARD_AWARDED = _dated("award_id", "awarded_on")
INCIDENT_ONLY = _only("incident_id")
CASE_ONLY = _only("case_id")
ASSIGNMENT_ON = _dated("assignment_id", "on")
ASSIGNMENT_ONLY = _only("assignment_id")
APPEAL_ONLY = _only("appeal_id")
PAYMENT_AS_OF = _dated("payment_id", "as_of")
INVOICE_ONLY = _only("invoice_id")
ENTITY_PAIR = (req("entity"), req("entity_id", "int"))
SEASON_PATH = (req("season_id", "int"), req("path"))
BUNDLE_PAIR = (req("left"), req("right"))
WRITE_OFF_REQUEST = (req("invoice_id", "int"), req("amount", "cents"),
                     req("reason"), req("requested_by"),
                     req("requested_on", "date"))
WRITE_OFF_DECIDE = (req("request_id", "int"),
                    A("approve", "bool", default=True), req("decided_by"),
                    req("decided_on", "date"), A("notes"))
INVOICE_COUNT_FIRST_DUE = (req("invoice_id", "int"), req("count", "int"),
                           req("first_due", "date"))
PARTY_REFUND = (req("amount", "cents"), A("refunded_on", "date"),
                A("reason"), A("team_id", "int"), A("player_id", "int"),
                A("preview", "bool"))
SETTLEMENT_PLAN = (req("count", "int"), req("first_due", "date"), *AS_OF,
                   A("cadence", default="monthly"), A("team_id", "int"),
                   A("player_id", "int"))
CUP_ENTRY_GATES = (A("min_tier", "int", default=1),
                   A("max_tier", "int", default=3),
                   A("min_registered_players", "int", default=11))
