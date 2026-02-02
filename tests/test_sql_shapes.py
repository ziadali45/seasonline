"""Shared SQL shapes: exact fragments the domain queries compose."""

from seasonline.errors import InputError
from seasonline.sql_shapes import (
    AUDIT_SELECT,
    CARD_TOTALS_COLUMNS,
    UNALLOCATED_PAYMENTS,
    active_suspension_clause,
    assignment_fixture_join,
    json_in,
)
from tests.factories import refused


def test_assignment_fixture_join_walks_to_division() -> None:
    fragment = assignment_fixture_join("f.scheduled_on = ?")
    assert fragment == (
        " FROM official_assignments a"
        " JOIN fixtures f ON f.id = a.fixture_id"
        " JOIN divisions d ON d.id = f.division_id"
        " WHERE f.scheduled_on = ?")


def test_audit_select_carries_every_chain_column() -> None:
    assert AUDIT_SELECT == (
        "SELECT id, at, actor, action, entity, entity_id, detail,"
        " prev_hash, hash FROM audit_log")


def test_unallocated_payments_scope_is_open_money_only() -> None:
    assert UNALLOCATED_PAYMENTS.endswith(
        "WHERE status IN ('received','part-allocated')")
    assert "SUM(unallocated_cents)" in UNALLOCATED_PAYMENTS


def test_card_totals_columns_weight_reds_at_three() -> None:
    assert "AS yellows" in CARD_TOTALS_COLUMNS
    assert "AS reds" in CARD_TOTALS_COLUMNS
    assert "WHEN 'red-card' THEN 3" in CARD_TOTALS_COLUMNS


def test_json_in_allowlist_refuses_unknown_column() -> None:
    assert json_in("team_id") == "team_id IN (SELECT value FROM json_each(?))"
    with refused("json_in_column", InputError, "player_id; DROP"):
        json_in("player_id; DROP")


def test_active_suspension_clause_aliases() -> None:
    assert active_suspension_clause() == (
        "status = 'active' AND starts_on <= ?"
        " AND (ends_on IS NULL OR ends_on >= ?)")
    assert active_suspension_clause("s").startswith("s.status = 'active'")
    with refused("suspension_alias", InputError, "x"):
        active_suspension_clause("x")


def test_open_invoice_clause_aliases() -> None:
    from seasonline.sql_shapes import OPEN_INVOICE_STATUSES, open_invoice_clause

    assert OPEN_INVOICE_STATUSES == ("issued", "part-paid", "overdue")
    assert open_invoice_clause() == "status IN ('issued','part-paid','overdue')"
    assert open_invoice_clause("i").startswith("i.status IN (")
    with refused("invoice_alias", InputError, "x"):
        open_invoice_clause("x")


def test_live_and_upcoming_fixture_clauses() -> None:
    from seasonline.sql_shapes import live_fixture_clause, upcoming_fixture_clause

    assert live_fixture_clause() == (
        "f.status IN ('scheduled','confirmed','played')")
    assert "'forfeited'" in live_fixture_clause(rest=True)
    assert live_fixture_clause("", rest=True).startswith("status IN (")
    assert upcoming_fixture_clause("a") == "a.status IN ('scheduled','confirmed')"
    with refused("fixture_alias", InputError, "z"):
        upcoming_fixture_clause("z")


def test_team_fixture_clause_binds_both_sides() -> None:
    from seasonline.sql_shapes import team_fixture_clause

    clause = team_fixture_clause()
    assert clause.count("json_each(?)") == 2
    assert "f.home_team_id" in clause and "f.away_team_id" in clause
    assert team_fixture_clause("").startswith("(home_team_id")
    with refused("fixture_alias", InputError, "q"):
        team_fixture_clause("q")


def test_season_scope_fragments_exact() -> None:
    from seasonline.sql_shapes import FIXTURE_EITHER_TEAM_JOIN, SEASON_WHERE

    assert SEASON_WHERE == " WHERE d.season_id = ?"
    assert FIXTURE_EITHER_TEAM_JOIN == (
        " JOIN teams t ON t.id IN (f.home_team_id, f.away_team_id)")
