"""Verb declaration types and shared argument shapes.

One home for the ``Arg``/``Verb`` records and the ``A``/``req``/``D``
builders every verb table uses, plus the argument tuples several leaves
share verbatim (division-plus-as-of and friends) so a shape change is
one edit, not a sweep through near-identical rows.
"""

from __future__ import annotations

from dataclasses import dataclass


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
