"""The offence fixture never serves the ban it created, everywhere."""

from seasonline.discipline_followthrough import ServingFixture, assess_serving_ledger


def test_ledger_excludes_offence_fixture() -> None:
    fixtures = (ServingFixture(1, 10, "2026-09-05", "played"),
                ServingFixture(2, 10, "2026-09-12", "played"),
                ServingFixture(3, 10, "2026-09-19", "played"))
    ledger = assess_serving_ledger(
        matches_banned=2, starts_on="2026-09-05", scope_division_id=10,
        fixtures=fixtures, as_of="2026-09-30", offence_fixture_id=1)
    assert [(entry.fixture_id, entry.reason) for entry in ledger.entries] == [
        (1, "offence_fixture"), (2, "counted"), (3, "counted")]
    assert ledger.served == 2
    assert ledger.completed_on == "2026-09-19"
