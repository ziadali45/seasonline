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
