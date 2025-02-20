"""Arrears escalation stages and report at an explicit as_of."""

from seasonline import fees_escalation
from seasonline.repository import Repository
from tests.factories import issued_invoice, league_setup


def test_stage_boundaries() -> None:
    cases = [(-3, "current"), (0, "current"), (1, "reminder"),
             (7, "reminder"), (8, "warning"), (30, "warning"),
             (31, "final-notice"), (60, "final-notice"),
             (61, "suspension-referral"), (400, "suspension-referral")]
    for days, expected in cases:
        assert fees_escalation.stage_for(days)["stage"] == expected
    warning = fees_escalation.stage_for(8)
    assert warning["late_fee_basis_points"] == 250
    assert warning["next_stage"] == "final-notice"
    assert warning["days_until_next_stage"] == 23
    top = fees_escalation.stage_for(61)
    assert top["next_stage"] is None
    assert top["days_until_next_stage"] is None


def test_escalation_report_stages_open_balances(repo: Repository) -> None:
    esc_setup = league_setup(repo)
    issued_invoice(repo, esc_setup, 1000, "2026-10-20")
    issued_invoice(repo, esc_setup, 2000, "2026-12-10")
    issued_invoice(repo, esc_setup, 4000, "2027-01-10")
    report = fees_escalation.escalation_report(repo, as_of="2027-01-01")
    stages = [escalation_row["stage"] for escalation_row in report["invoices"]]
    assert stages == ["suspension-referral", "warning", "current"]
    assert report["open_balance_cents"] == 7000
    assert report["escalated_cents"] == 3000
    assert report["summary"]["warning"] == {
        "invoices": 1, "balance_cents": 2000}
    warning_row = report["invoices"][1]
    assert warning_row["days_overdue"] == 22
    assert warning_row["next_stage_on"] == "2027-01-10"
