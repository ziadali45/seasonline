"""Shared SQL join shapes: one home per recurring table relationship.

Domain queries bind every value as a parameter; these constants carry only
fixed join text between spec tables, so a schema rename touches one line
instead of every query that walks fixtures up to their division or season.
Callers concatenate a shape into their own SELECT and keep their filters,
ordering and placeholders local and explicit.
"""

from __future__ import annotations

from seasonline.errors import InputError

# Fixture alias ``f`` up to its division alias ``d``.
FIXTURE_DIVISION_JOIN = " JOIN divisions d ON d.id = f.division_id"
# Team alias ``t`` up to its division alias ``d``.
TEAM_DIVISION_JOIN = " JOIN divisions d ON d.id = t.division_id"
# Suspension alias ``s`` to its originating case fixture ``cf`` (scope).
SUSPENSION_CASE_JOINS = (" LEFT JOIN discipline_cases c ON c.id = s.case_id"
                         " LEFT JOIN fixtures cf ON cf.id = c.fixture_id")
# Card-points weighting shared by standings tiebreak and card totals.
CARD_POINTS_CASE = ("CASE e.event_type WHEN 'yellow-card' THEN 1"
                    " WHEN 'red-card' THEN 3 ELSE 0 END")
# Fixture alias ``f`` to both playing teams as ``h`` (home) and ``a`` (away).
FIXTURE_TEAMS_JOIN = (" JOIN teams h ON h.id = f.home_team_id"
                      " JOIN teams a ON a.id = f.away_team_id")


def active_suspension_clause(alias: str = "") -> str:
    """WHERE fragment for a suspension active on a bound date.

    ``alias`` is an allowlisted table alias (``""`` or ``"s"``); the
    two date placeholders bind the same day twice.  One home for the
    active-on-date definition so eligibility, matchday and audit
    queries cannot drift on inclusive end dates.
    """
    if alias not in ("", "s"):
        raise InputError("suspension_alias", f"unknown alias {alias!r}")
    prefix = f"{alias}." if alias else ""
    return (f"{prefix}status = 'active' AND {prefix}starts_on <= ?"
            f" AND ({prefix}ends_on IS NULL OR {prefix}ends_on >= ?)")
