"""Pure serving ledger: exact entries, scope, property."""

import random

from seasonline.discipline_followthrough import (
    ServingFixture,
    assess_serving_ledger,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals

FIXTURES = (
    ServingFixture(1, 10, "2026-09-05", "played"),
    ServingFixture(2, 10, "2026-09-12", "played"),
    ServingFixture(3, 20, "2026-09-19", "played"),
    ServingFixture(4, 10, "2026-09-26", "postponed"),
    ServingFixture(5, 10, "2026-10-03", "forfeited"),
    ServingFixture(6, 10, "2026-10-10", "played"),
    ServingFixture(7, 10, "2026-10-17", "scheduled"),
    ServingFixture(8, 20, "2026-10-24", "confirmed"),
)


def test_scoped_ledger_counts_only_case_division() -> None:
    ledger = assess_serving_ledger(
        matches_banned=2, starts_on="2026-09-10", scope_division_id=10,
        fixtures=FIXTURES, as_of="2026-10-15")
    assert [(entry.fixture_id, entry.reason) for entry in ledger.entries] == [
        (1, "before_start"), (2, "counted"), (3, "wrong_division"),
        (4, "not_played"), (5, "counted"), (6, "beyond_ban"),
        (7, "not_played"), (8, "wrong_division")]
    assert (ledger.served, ledger.remaining, ledger.over_served) == (3, 0, 1)
    assert ledger.completed_on == "2026-10-03"
    assert ledger.next_counting_fixture_id == 7
    assert [(row.division_id, row.counted, row.ignored)
            for row in ledger.by_division] == [(10, 3, 3), (20, 0, 2)]


def test_unscoped_ledger_counts_every_competition() -> None:
    ledger = assess_serving_ledger(
        matches_banned=5, starts_on="2026-09-01", scope_division_id=None,
        fixtures=FIXTURES, as_of="2026-10-15")
    assert ledger.served == 5
    assert ledger.remaining == 0
    assert ledger.completed_on == "2026-10-10"
    assert ledger.next_counting_fixture_id == 7
    early = assess_serving_ledger(
        matches_banned=5, starts_on="2026-09-01", scope_division_id=None,
        fixtures=FIXTURES, as_of="2026-09-20")
    assert (early.served, early.remaining) == (3, 2)
    assert early.completed_on is None
    assert [entry.reason for entry in early.entries[-3:]] == [
        "after_as_of", "not_played", "not_played"]


def test_serving_ledger_input_refusals() -> None:
    assert_refusals([
        ("matches_banned", lambda: assess_serving_ledger(
            matches_banned=0, starts_on="2026-09-01", scope_division_id=None,
            fixtures=(), as_of="2026-10-01")),
        ("serving_as_of", lambda: assess_serving_ledger(
            matches_banned=1, starts_on="2026-09-10", scope_division_id=None,
            fixtures=(), as_of="2026-09-01")),
        ("date_format", lambda: assess_serving_ledger(
            matches_banned=1, starts_on="01/09/2026", scope_division_id=None,
            fixtures=(), as_of="2026-10-01")),
    ], InputError)
    empty_ledger = assess_serving_ledger(
        matches_banned=3, starts_on="2026-09-01", scope_division_id=10,
        fixtures=(), as_of="2026-10-01")
    assert (empty_ledger.served, empty_ledger.remaining) == (0, 3)
    assert empty_ledger.entries == ()
    assert empty_ledger.next_counting_fixture_id is None


def test_serving_ledger_counts_reconcile_property() -> None:
    rng = random.Random(20260912)
    statuses = ("played", "forfeited", "scheduled", "confirmed",
                "postponed", "cancelled")
    for _trial in range(250):
        banned = rng.randint(1, 6)
        scope = rng.choice((None, 10, 20))
        rows = tuple(ServingFixture(
            index + 1, rng.choice((10, 20)),
            f"2026-{rng.randint(9, 12):02d}-{rng.randint(1, 28):02d}",
            rng.choice(statuses)) for index in range(rng.randint(0, 14)))
        ledger = assess_serving_ledger(
            matches_banned=banned, starts_on="2026-09-15",
            scope_division_id=scope, fixtures=rows, as_of="2026-11-15")
        counted_entries = [entry for entry in ledger.entries if entry.counted]
        assert ledger.served == len(counted_entries)
        assert ledger.remaining == max(0, banned - ledger.served)
        assert ledger.over_served == max(0, ledger.served - banned)
        assert sum(row.counted for row in ledger.by_division) == ledger.served
        assert sum(row.counted + row.ignored
                   for row in ledger.by_division) == len(rows)
        if ledger.served >= banned:
            assert ledger.completed_on == counted_entries[banned - 1].scheduled_on
        else:
            assert ledger.completed_on is None
