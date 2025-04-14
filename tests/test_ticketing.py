"""Gate fixture facts: validation refuses fabricated gate data."""

from datetime import date

from seasonline.errors import InputError
from seasonline.ticketing import GateFixture, checked_gate
from tests.factories import assert_refusals


def gate_row(fixture_id: int = 1, **overrides: object) -> GateFixture:
    """One played Premier fixture, 800 in a 1,000-capacity venue."""
    gate_base = GateFixture(gate_fixture_id=fixture_id, gate_division="Premier",
        gate_tier=1, gate_home="Alpha", gate_away="Beta", gate_on=date(2026, 9, 5),
        gate_status="played", gate_attendance=800, gate_capacity=1000,
        gate_venue="North Ground")
    return gate_base._replace(**overrides)


def test_checked_gate_sorts_by_date_then_id() -> None:
    gate_later = gate_row(2, gate_on=date(2026, 9, 12))
    gate_earlier = gate_row(3, gate_on=date(2026, 9, 5))
    assert [row.gate_fixture_id for row in checked_gate((gate_later, gate_earlier))] == [3, 2]


def test_checked_gate_refuses_malformed_facts() -> None:
    assert_refusals((
        ("gate_fixtures_empty", lambda: checked_gate(())),
        ("gate_fixture_id", lambda: checked_gate((gate_row(0),))),
        ("gate_fixture_duplicate", lambda: checked_gate((gate_row(1), gate_row(1)))),
        ("gate_names_blank", lambda: checked_gate((gate_row(gate_home=" "),))),
        ("gate_club_self", lambda: checked_gate((gate_row(gate_away="Alpha"),))),
        ("gate_tier", lambda: checked_gate((gate_row(gate_tier=21),))),
        ("gate_attendance_negative", lambda: checked_gate((gate_row(gate_attendance=-1),))),
        ("gate_capacity_negative", lambda: checked_gate((gate_row(gate_capacity=-5),))),
    ), InputError)


def test_checked_gate_keeps_unmeasured_facts_visible() -> None:
    gate_unmeasured = gate_row(gate_attendance=None, gate_capacity=None, gate_venue=None)
    gate_checked = checked_gate((gate_unmeasured,))
    assert gate_checked[0].gate_attendance is None and gate_checked[0].gate_capacity is None
