"""Sponsorship packages: rate card, pro-rating, exclusivity, invoicing."""

import random

from seasonline.errors import InputError
from seasonline.sponsorship import package_quote
from tests.factories import assert_refusals

SEASON = {"season_starts_on": "2026-08-01", "season_ends_on": "2027-05-31"}


def _quote(tier: str = "official", rights: tuple = ("board", "programme"),
           starts_on: str = "2026-08-01", ends_on: str = "2027-05-31"):
    return package_quote(tier, rights, starts_on=starts_on,
                         ends_on=ends_on, **SEASON)


def test_package_quote_full_season_rate_card() -> None:
    full = _quote()
    assert full.quote_season_cents == 850_000
    assert full.quote_prorated_cents == 850_000
    assert full.quote_share_bp == 10_000
    assert (full.quote_covered_days, full.quote_season_days) == (304, 304)
    title = _quote(tier="title", rights=("naming",))
    assert title.quote_season_cents == 3_750_000
    supplier = _quote(tier="supplier", rights=("programme",))
    assert supplier.quote_season_cents == 125_000


def test_package_quote_midseason_prorating_floors() -> None:
    half = _quote(starts_on="2026-12-31")
    assert half.quote_covered_days == 152
    assert half.quote_prorated_cents == 425_000
    assert half.quote_share_bp == 5000
    one_day = _quote(starts_on="2027-05-31")
    assert one_day.quote_prorated_cents == 850_000 // 304
    assert one_day.quote_share_bp == 32


def test_package_quote_refusals() -> None:
    quote_cases = (
        ("sponsor_tier", lambda: _quote(tier="headline")),
        ("sponsor_rights_empty", lambda: _quote(rights=())),
        ("sponsor_right_unknown", lambda: _quote(rights=("tattoo",))),
        ("sponsor_right_duplicate", lambda: _quote(rights=("board", "board"))),
        ("sponsor_season_span", lambda: package_quote(
            "official", ("board",), season_starts_on="2027-01-01",
            season_ends_on="2026-01-01", starts_on="2026-08-01",
            ends_on="2027-05-31")),
        ("sponsor_cover_span",
         lambda: _quote(starts_on="2027-01-01", ends_on="2026-12-01")),
        ("sponsor_cover_outside_season",
         lambda: _quote(starts_on="2026-07-01")),
        ("sponsor_cover_outside_season", lambda: _quote(ends_on="2027-06-01")),
    )
    assert_refusals(quote_cases, InputError)


def test_package_quote_property_prorated_never_exceeds_season() -> None:
    rng = random.Random(260504)
    for quote_trial in range(60):
        start_month = rng.randint(8, 12)
        quoted = _quote(starts_on=f"2026-{start_month:02d}-01")
        assert 0 < quoted.quote_prorated_cents <= quoted.quote_season_cents
        assert quote_trial >= 0


def _deal(sponsor: str, category: str, rights: tuple, *,
          deal_starts_on: str = "2026-08-01",
          deal_ends_on: str = "2027-05-31", deal_exclusive: bool = True):
    from seasonline.sponsorship import SponsorDeal

    return SponsorDeal(sponsor, category, rights, deal_starts_on,
                       deal_ends_on, deal_exclusive)


def test_exclusivity_conflicts_by_category_right_and_naming() -> None:
    from seasonline.sponsorship import exclusivity_conflicts

    deals = [_deal("BankCo", "banking", ("naming", "board")),
             _deal("InsureCo", "insurance", ("naming",)),
             _deal("BankTwo", "banking", ("programme",)),
             _deal("ShirtCo", "apparel", ("shirt",)),
             _deal("KitCo", "retail", ("shirt",), deal_exclusive=False)]
    assert exclusivity_conflicts(deals) == (
        "naming_conflict:BankCo/InsureCo",
        "category_exclusive:banking:BankCo/BankTwo",
        "right_exclusive:shirt:ShirtCo/KitCo")
    later = _deal("BankTwo", "banking", ("programme",),
                  deal_starts_on="2027-08-01", deal_ends_on="2028-05-31")
    assert exclusivity_conflicts([deals[0], later]) == ()
    open_pair = [_deal("A", "banking", ("board",), deal_exclusive=False),
                 _deal("B", "banking", ("programme",), deal_exclusive=False)]
    assert exclusivity_conflicts(open_pair) == ()


def test_sponsor_instalments_and_late_charge_exact() -> None:
    from seasonline.sponsorship import sponsor_instalments, sponsor_late_charge

    plan = sponsor_instalments(100_001, 3, first_due_on="2026-08-31")
    assert [row.instalment_cents for row in plan] == [33334, 33334, 33333]
    assert [row.instalment_due_on for row in plan] == [
        "2026-08-31", "2026-11-30", "2027-02-28"]
    assert sum(row.instalment_cents for row in plan) == 100_001
    def late_at(day: str) -> int:
        return sponsor_late_charge(100_000, due_on="2026-09-01", as_of=day)
    assert late_at("2026-09-15") == 0
    assert late_at("2026-09-16") == 1500
    assert late_at("2026-11-15") == 4500  # 61 days past grace: 3 started months


def test_sponsor_deal_and_instalment_refusals() -> None:
    from seasonline.sponsorship import (
        exclusivity_conflicts,
        sponsor_instalments,
        sponsor_late_charge,
    )

    deal_cases = (
        ("sponsor_deal_name",
         lambda: exclusivity_conflicts([_deal(" ", "banking", ("board",))])),
        ("sponsor_deal_category",
         lambda: exclusivity_conflicts([_deal("A", " ", ("board",))])),
        ("sponsor_right_unknown",
         lambda: exclusivity_conflicts([_deal("A", "banking", ("tattoo",))])),
        ("sponsor_deal_span", lambda: exclusivity_conflicts([_deal(
            "A", "banking", ("board",), deal_starts_on="2027-01-01",
            deal_ends_on="2026-01-01")])),
        ("sponsor_deal_duplicate", lambda: exclusivity_conflicts(
            [_deal("A", "banking", ("board",)),
             _deal("A", "retail", ("shirt",))])),
        ("sponsor_instalment_total",
         lambda: sponsor_instalments(0, 3, first_due_on="2026-08-01")),
        ("sponsor_instalment_count",
         lambda: sponsor_instalments(1000, 25, first_due_on="2026-08-01")),
        ("sponsor_instalment_interval", lambda: sponsor_instalments(
            1000, 3, first_due_on="2026-08-01", interval_months=13)),
        ("sponsor_late_amount", lambda: sponsor_late_charge(
            0, due_on="2026-09-01", as_of="2026-10-01")),
        ("sponsor_late_grace", lambda: sponsor_late_charge(
            1000, due_on="2026-09-01", as_of="2026-10-01", grace_days=91)),
        ("sponsor_late_rate", lambda: sponsor_late_charge(
            1000, due_on="2026-09-01", as_of="2026-10-01",
            late_bp_per_month=2001)),
    )
    assert_refusals(deal_cases, InputError)


def test_renewal_uplift_less_loyalty() -> None:
    from seasonline.sponsorship import renewal_quote

    new_sponsor = renewal_quote(1_000_000, seasons_held=0)
    assert new_sponsor.renewal_cents == 1_050_000
    assert new_sponsor.renewal_change_bp == 500
    loyal = renewal_quote(1_000_000, seasons_held=3)
    assert loyal.renewal_loyalty_bp == 300
    assert loyal.renewal_cents == 1_020_000
    capped = renewal_quote(1_000_000, seasons_held=30)
    assert capped.renewal_loyalty_bp == 1000
    assert capped.renewal_cents == 950_000
    assert capped.renewal_change_bp == -500


def test_invoiced_reconciliation_statuses_and_gaps() -> None:
    from seasonline.sponsorship import invoiced_reconciliation

    settled = invoiced_reconciliation(850_000, 850_000, 850_000)
    assert settled.reconciliation_status == "settled"
    assert settled.reconciliation_invoiced_bp == 10_000
    part = invoiced_reconciliation(850_000, 425_000, 400_000)
    assert part.reconciliation_status == "part_invoiced"
    assert part.reconciliation_uninvoiced_cents == 425_000
    assert part.reconciliation_outstanding_cents == 25_000
    assert part.reconciliation_invoiced_bp == 5000
    awaiting = invoiced_reconciliation(850_000, 850_000, 0)
    assert awaiting.reconciliation_status == "awaiting_payment"
    over = invoiced_reconciliation(850_000, 900_000, 900_000)
    assert over.reconciliation_status == "over_invoiced"
    assert over.reconciliation_uninvoiced_cents == -50_000
    overpaid = invoiced_reconciliation(850_000, 850_000, 860_000)
    assert overpaid.reconciliation_status == "over_paid"
    assert overpaid.reconciliation_outstanding_cents == -10_000


def test_renewal_and_reconciliation_refusals() -> None:
    from seasonline.sponsorship import invoiced_reconciliation, renewal_quote

    renewal_cases = (
        ("sponsor_renewal_base", lambda: renewal_quote(0, seasons_held=1)),
        ("sponsor_renewal_seasons",
         lambda: renewal_quote(1000, seasons_held=51)),
        ("sponsor_renewal_uplift",
         lambda: renewal_quote(1000, seasons_held=1, uplift_bp=5001)),
        ("sponsor_renewal_loyalty", lambda: renewal_quote(
            1000, seasons_held=1, loyalty_bp_per_season=1001)),
        ("sponsor_renewal_loyalty_cap", lambda: renewal_quote(
            1000, seasons_held=1, loyalty_cap_bp=5001)),
        ("sponsor_reconciliation_package",
         lambda: invoiced_reconciliation(0, 0, 0)),
        ("sponsor_reconciliation_invoiced",
         lambda: invoiced_reconciliation(1000, -1, 0)),
        ("sponsor_reconciliation_paid",
         lambda: invoiced_reconciliation(1000, 0, -1)),
    )
    assert_refusals(renewal_cases, InputError)


def _issued_sponsor_invoice(repo, setup, sponsor_id: int, cents: int):
    from seasonline.domain_fees import add_invoice_line, create_invoice, issue_invoice
    from tests.factories import ACTOR, AT

    sponsor_invoice = create_invoice(
        repo, season_id=int(setup["season"]["id"]), issued_on="2026-08-01",
        description="Sponsorship instalment", actor=ACTOR, at=AT,
        sponsor_id=sponsor_id)
    add_invoice_line(repo, int(sponsor_invoice["id"]),
                     description="Board rights", quantity=1,
                     unit_cents=cents, actor=ACTOR, at=AT)
    return sponsor_invoice, issue_invoice


def test_sponsor_invoice_link_maintains_invoiced_cents(repo, setup) -> None:
    from seasonline.domain_payments import void_invoice
    from tests.factories import ACTOR, AT

    sponsor = repo.create("sponsor", {"name": "BankCo",
                                      "package_name": "official",
                                      "amount_cents": 850_000},
                          actor=ACTOR, at=AT, status="active")
    invoice, issue_invoice = _issued_sponsor_invoice(
        repo, setup, int(sponsor["id"]), 425_000)  # draft, not yet invoiced
    assert repo.get("sponsor", int(sponsor["id"]))["invoiced_cents"] in (0, None)
    issue_invoice(repo, int(invoice["id"]), actor=ACTOR, at=AT,
                  as_of="2026-08-01")
    assert repo.get("sponsor", int(sponsor["id"]))["invoiced_cents"] == 425_000
    void_invoice(repo, int(invoice["id"]), actor=ACTOR, at=AT,
                 reason="issued in error")
    assert repo.get("sponsor", int(sponsor["id"]))["invoiced_cents"] == 0


def test_invoice_sponsor_migration_upgrades_older_database(tmp_path) -> None:
    from seasonline.store import MIGRATIONS, Store

    assert MIGRATIONS[-1][:2] == (9, "invoice sponsor link")
    db_file = tmp_path / "older.db"
    with Store.open(db_file) as fresh_store:
        assert fresh_store.schema_version() == 9
        fresh_store.execute("ALTER TABLE invoices DROP COLUMN sponsor_id")
        fresh_store.execute(
            "UPDATE schema_meta SET value = '8' WHERE key = 'schema_version'")
    with Store.open(db_file) as upgraded_store:
        assert upgraded_store.schema_version() == 9
        columns = {row["name"] for row in upgraded_store.query(
            "PRAGMA table_info(invoices)", ())}
        assert "sponsor_id" in columns


def test_sponsor_board_over_stored_sponsors_and_invoices(repo, setup) -> None:
    from seasonline.sponsorship_adapters import sponsor_board
    from tests.factories import ACTOR, AT

    window = {"starts_on": "2026-08-01", "ends_on": "2027-05-31"}
    sponsor = repo.create("sponsor", {
        "name": "BankCo", "package_name": "banking",
        "amount_cents": 850_000, **window}, actor=ACTOR, at=AT,
        status="active")
    repo.create("sponsor", {
        "name": "BankTwo", "package_name": "banking",
        "amount_cents": 100_000, **window}, actor=ACTOR, at=AT,
        status="active")  # second banking sponsor
    board_invoice, issue_board_invoice = _issued_sponsor_invoice(
        repo, setup, int(sponsor["id"]), 425_000)
    issue_board_invoice(repo, int(board_invoice["id"]), actor=ACTOR, at=AT,
                  as_of="2026-08-02")  # board reads it as invoiced
    board = sponsor_board(repo, as_of="2026-09-01")
    assert board["sponsor_count"] == 2
    assert board["invoiced_cents"] == 425_000
    assert board["exclusivity_conflicts"] == [
        "category_exclusive:banking:BankCo/BankTwo"]
    bank = board["sponsors"][0]
    assert bank["reconciliation_status"] == "part_invoiced"
    assert bank["uninvoiced_cents"] == 425_000
