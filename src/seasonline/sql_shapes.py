"""Shared SQL join shapes: one home per recurring table relationship.

Domain queries bind every value as a parameter; these constants carry only
fixed join text between spec tables, so a schema rename touches one line
instead of every query that walks fixtures up to their division or season.
Callers concatenate a shape into their own SELECT and keep their filters,
ordering and placeholders local and explicit.
"""

from __future__ import annotations

# Fixture alias ``f`` up to its division alias ``d``.
FIXTURE_DIVISION_JOIN = " JOIN divisions d ON d.id = f.division_id"
# Team alias ``t`` up to its division alias ``d``.
TEAM_DIVISION_JOIN = " JOIN divisions d ON d.id = t.division_id"
# Fixture alias ``f`` to both playing teams as ``h`` (home) and ``a`` (away).
FIXTURE_TEAMS_JOIN = (" JOIN teams h ON h.id = f.home_team_id"
                      " JOIN teams a ON a.id = f.away_team_id")
