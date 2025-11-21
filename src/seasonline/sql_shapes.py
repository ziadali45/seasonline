"""Shared SQL join shapes: one home per recurring table relationship.

Domain queries bind every value as a parameter; these constants carry only
fixed join text between spec tables, so a schema rename touches one line
instead of every query that walks fixtures up to their division or season.
Callers concatenate a shape into their own SELECT and keep their filters,
ordering and placeholders local and explicit.
"""

from __future__ import annotations

from seasonline.errors import InputError

# Open invoice statuses: issued money still owing, in lifecycle order.
# One home so allocation, arrears, late fees, reports and closeout can
# never disagree about which invoices count as open.
OPEN_INVOICE_STATUSES = ("issued", "part-paid", "overdue")
OPEN_INVOICE_SQL = "status IN ('issued','part-paid','overdue')"

# Live fixture statuses for conflict checks (played still occupies its
# slot historically; forfeited counts for rest, not for pitch clashes).
LIVE_FIXTURE_SQL = "status IN ('scheduled','confirmed','played')"
REST_FIXTURE_SQL = "status IN ('scheduled','confirmed','played','forfeited')"
UPCOMING_FIXTURE_SQL = "status IN ('scheduled','confirmed')"

def _alias_prefix(alias: str, allowed: tuple[str, ...], code: str) -> str:
    """Validated ``alias.`` prefix (empty for no alias), never raw input."""
    if alias not in allowed:
        raise InputError(code, f"unknown alias {alias!r}")
    return f"{alias}." if alias else ""


def open_invoice_clause(alias: str = "") -> str:
    """Open-invoice clause for an allowlisted invoice alias."""
    return _alias_prefix(alias, ("", "i"), "invoice_alias") + OPEN_INVOICE_SQL


def live_fixture_clause(alias: str = "f", *, rest: bool = False) -> str:
    """Live-fixture clause; ``rest`` also counts forfeited fixtures."""
    base = REST_FIXTURE_SQL if rest else LIVE_FIXTURE_SQL
    return _alias_prefix(alias, ("", "f"), "fixture_alias") + base


def upcoming_fixture_clause(alias: str = "f") -> str:
    """Fixtures still to play, for an allowlisted fixture alias."""
    prefix = _alias_prefix(alias, ("", "f", "a", "b"), "fixture_alias")
    return prefix + UPCOMING_FIXTURE_SQL


def team_fixture_clause(alias: str = "f") -> str:
    """Either-side team match against one bound json_each id list.

    The same id list binds twice (home and away); callers pass
    ``json_ids(team_ids)`` for both placeholders, in that order.
    """
    prefix = _alias_prefix(alias, ("", "f"), "fixture_alias")
    return (f"({prefix}home_team_id IN (SELECT value FROM json_each(?))"
            f" OR {prefix}away_team_id IN (SELECT value FROM json_each(?)))")

# Fixture alias ``f`` up to its division alias ``d``.
FIXTURE_DIVISION_JOIN = " JOIN divisions d ON d.id = f.division_id"
# Team alias ``t`` up to its division alias ``d``.
TEAM_DIVISION_JOIN = " JOIN divisions d ON d.id = t.division_id"
# Fixtures ``f`` with their division ``d``: the FROM every season-scoped
# fixture read starts from, spelled once.
FIXTURES_WITH_DIVISION = " FROM fixtures f" + FIXTURE_DIVISION_JOIN
# Invoice alias ``i`` to its team ``t`` / player ``p`` name rows.
INVOICE_TEAM_LEFT_JOIN = " LEFT JOIN teams t ON t.id = i.team_id"
INVOICE_PLAYER_LEFT_JOIN = " LEFT JOIN players p ON p.id = i.player_id"
# Discipline case alias ``c`` to its subject team ``t`` / player ``p``.
CASE_TEAM_JOIN = " JOIN teams t ON t.id = c.team_id"
CASE_TEAM_LEFT_JOIN = " LEFT JOIN teams t ON t.id = c.team_id"
CASE_PLAYER_LEFT_JOIN = " LEFT JOIN players p ON p.id = c.player_id"
# Registration alias ``r`` to optional player ``p`` / team ``t`` rows.
REGISTRATION_PLAYER_LEFT_JOIN = " LEFT JOIN players p ON p.id = r.player_id"
REGISTRATION_TEAM_LEFT_JOIN = " LEFT JOIN teams t ON t.id = r.team_id"
# Official assignment alias ``a`` to its fixture ``f``.
ASSIGNMENT_FIXTURE_JOIN = " JOIN fixtures f ON f.id = a.fixture_id"
# Match event alias ``e`` to its fixture ``f``.
EVENT_FIXTURE_JOIN = " JOIN fixtures f ON f.id = e.fixture_id"
# Suspension alias ``s`` to the player's registrations ``r`` / row ``p``.
SUSPENSION_REGISTRATION_JOIN = " JOIN registrations r ON r.player_id = s.player_id"
SUSPENSION_PLAYER_JOIN = " JOIN players p ON p.id = s.player_id"
# Registration alias ``r`` to its player name row ``p`` (join only).
REGISTRATION_PLAYER_NAME_JOIN = " JOIN players p ON p.id = r.player_id"
# Match event alias ``e`` to its player ``p`` / team ``t`` name rows.
EVENT_PLAYER_JOIN = " JOIN players p ON p.id = e.player_id"
EVENT_TEAM_JOIN = " JOIN teams t ON t.id = e.team_id"
# Playoff bracket alias ``b`` up to its division alias ``d``.
BRACKET_DIVISION_JOIN = " JOIN divisions d ON d.id = b.division_id"
# Suspension alias ``s`` to its originating case fixture ``cf`` (scope).
# Valid clearance covering a bound day for player alias ``p``;
# bind the day twice (cleared_on <= day, expires_on >= day).
COVERING_CLEARANCE_EXISTS = (
    "NOT EXISTS (SELECT 1 FROM medical_clearances m"
    " WHERE m.player_id = p.id AND m.status = 'valid'"
    " AND m.cleared_on <= ? AND m.expires_on >= ?)")
SUSPENSION_CASE_JOINS = (" LEFT JOIN discipline_cases c ON c.id = s.case_id"
                         " LEFT JOIN fixtures cf ON cf.id = c.fixture_id")
# Card-points weighting shared by standings tiebreak and card totals.
CARD_POINTS_CASE = ("CASE e.event_type WHEN 'yellow-card' THEN 1"
                    " WHEN 'red-card' THEN 3 ELSE 0 END")
# Card totals per player (event alias ``e``): yellows, reds, weighted
# points.  Card-totals verb and discipline report share the columns so
# the weighting cannot drift between the two readings.
CARD_TOTALS_COLUMNS = (" SUM(e.event_type = 'yellow-card') AS yellows,"
                       " SUM(e.event_type = 'red-card') AS reds,"
                       " SUM(" + CARD_POINTS_CASE + ") AS points")
# Approved registrations of one season, alias ``r``, season id bound.
APPROVED_SEASON_REGISTRATIONS = " WHERE r.season_id = ? AND r.status = 'approved'"
# Approved registrations of one team in one season, alias ``r``;
# bind team id then season id.
APPROVED_TEAM_SEASON_REGISTRATIONS = (
    " WHERE r.team_id = ? AND r.season_id = ? AND r.status = 'approved'")
# Registration alias ``r`` to its player alias ``p``.
REGISTRATION_PLAYER_JOIN = " FROM registrations r JOIN players p ON p.id = r.player_id"
# Count of registrations alias ``r``; callers add their filters.
REGISTRATION_COUNT = "SELECT COUNT(*) FROM registrations r"
# Registration alias ``r`` to its team alias ``t``.
REGISTRATION_TEAM_JOIN = " JOIN teams t ON t.id = r.team_id"
# Discipline case alias ``c`` to its optional fixture alias ``f``.
CASE_FIXTURE_LEFT_JOIN = " LEFT JOIN fixtures f ON f.id = c.fixture_id"
# Result alias ``r`` up to its fixture alias ``f``.
RESULT_FIXTURE_JOIN = " JOIN fixtures f ON f.id = r.fixture_id"
# Invoice alias ``i`` to its team alias ``t`` (inner).
INVOICE_TEAM_JOIN = " JOIN teams t ON t.id = i.team_id"
# Fixture alias ``f`` to its live (non-void) result alias ``r``.
FIXTURE_LIVE_RESULT_JOIN = " JOIN results r ON r.fixture_id = f.id AND r.status != 'void'"
# Open invoice alias ``i`` past due at a bound date.
OVERDUE_INVOICE_CLAUSE = " AND i.balance_cents > 0 AND i.due_on < ?"
# Fixture alias ``f`` to both playing teams as ``h`` (home) and ``a`` (away).
FIXTURE_TEAMS_JOIN = (" JOIN teams h ON h.id = f.home_team_id"
                      " JOIN teams a ON a.id = f.away_team_id")
# Late-fee line total for invoice alias ``i`` (monthly + tiered markers).
LATE_FEE_TOTAL = (
    " COALESCE((SELECT SUM(amount_cents) FROM invoice_lines"
    "   WHERE invoice_id = i.id AND status = 'active'"
    "   AND (description LIKE 'Late fee %'"
    "        OR description LIKE 'Tiered late fee %')), 0)"
    "   AS late_fee_cents")
# Invoice alias ``i`` to its team ``t`` and player ``p`` names.
INVOICE_PARTY_JOIN = (
    " t.name AS team_name, p.full_name AS player_name"
    " FROM invoices i LEFT JOIN teams t ON t.id = i.team_id"
    " LEFT JOIN players p ON p.id = i.player_id"
    " WHERE " + open_invoice_clause("i"))
# Bracket slot alias ``s`` to home/away/winner team names h/a/w.
BRACKET_SLOT_TEAMS = (
    " h.name AS home_team, a.name AS away_team, w.name AS winner"
    " FROM bracket_slots s"
    " LEFT JOIN teams h ON h.id = s.home_team_id"
    " LEFT JOIN teams a ON a.id = s.away_team_id"
    " LEFT JOIN teams w ON w.id = s.winner_team_id")


def assignment_fixture_join(where: str) -> str:
    """Assignments (``a``) up through fixture (``f``) to division (``d``),
    with the caller's first WHERE condition attached.

    Day-load, statement, move-check and familiarity queries all walk
    this relationship; one spelling keeps the aliases they select from
    (kickoff, match and turnaround minutes) identical everywhere.
    """
    return (" FROM official_assignments a" + ASSIGNMENT_FIXTURE_JOIN
            + FIXTURE_DIVISION_JOIN + " WHERE " + where)


# Full audit row selection; callers add their filter/order.  Chain
# verification needs every column, so the list is spelled once.
AUDIT_SELECT = ("SELECT id, at, actor, action, entity, entity_id, detail,"
                " prev_hash, hash FROM audit_log")

# Unallocated payment money still held, optionally scoped by the caller.
UNALLOCATED_PAYMENTS = ("SELECT COALESCE(SUM(unallocated_cents), 0)"
                        " FROM payments"
                        " WHERE status IN ('received','part-allocated')")


def active_suspension_clause(alias: str = "") -> str:
    """WHERE fragment for a suspension active on a bound date.

    ``alias`` is an allowlisted table alias (``""`` or ``"s"``); the
    two date placeholders bind the same day twice.  One home for the
    active-on-date definition so eligibility, matchday and audit
    queries cannot drift on inclusive end dates.
    """
    prefix = _alias_prefix(alias, ("", "s"), "suspension_alias")
    return (f"{prefix}status = 'active' AND {prefix}starts_on <= ?"
            f" AND ({prefix}ends_on IS NULL OR {prefix}ends_on >= ?)")


_JSON_ID_COLUMNS = ("team_id", "r.team_id", "fixture_id", "id", "player_id",
                    "home_team_id", "away_team_id",
                    "f.home_team_id", "f.away_team_id")


def json_in(column: str) -> str:
    """``column IN (json_each)`` fragment for a bound id list.

    ``column`` is allowlisted, never operator input; the ids themselves
    bind as one JSON parameter via ``repository.json_ids``.
    """
    if column not in _JSON_ID_COLUMNS:
        raise InputError("json_in_column", f"unknown id column {column!r}")
    return f"{column} IN (SELECT value FROM json_each(?))"


class ClauseBuilder:
    """Accumulate fixed WHERE clauses with their bound values in step.

    Clause text is always a literal or an allowlisted fragment from the
    caller; values bind as parameters, never interpolate.  One home for
    the clauses/params pairing so a filter cannot add its clause and
    forget its value (or the reverse) at any call site.
    """

    def __init__(self, *initial: str) -> None:
        self._clauses = list(initial)
        self._values: list[object] = []

    def add(self, clause: str, *values: object) -> None:
        self._clauses.append(clause)
        self._values.extend(values)

    def add_if(self, present: bool, clause: str, value: object) -> None:
        if present:
            self.add(clause, value)

    @property
    def where_sql(self) -> str:
        joined = " AND ".join(self._clauses)
        return f" WHERE {joined}" if joined else ""

    @property
    def bound(self) -> tuple[object, ...]:
        return tuple(self._values)
# Division alias ``d`` scoped to one bound season; callers append
# their own AND filters, ordering and placeholders after it.
SEASON_WHERE = " WHERE d.season_id = ?"
# Fixture alias ``f`` to either playing team as ``t`` (one row per side).
FIXTURE_EITHER_TEAM_JOIN = " JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)"
