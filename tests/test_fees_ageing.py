"""Fees ageing buckets beside escalation stages, with filters."""

from seasonline import fees_ageing
from seasonline.repository import Repository
from tests.factories import issued_invoice, league_setup


def test_ageing_buckets_and_stages(repo: Repository) -> None:
    test_ageing_setup = league_setup(repo)
    issued_invoice(repo, test_ageing_setup, 1000, "2026-12-20")
    issued_invoice(repo, test_ageing_setup, 2000, "2026-11-15")
    issued_invoice(repo, test_ageing_setup, 4000, "2026-09-01")
    issued_invoice(repo, test_ageing_setup, 8000, "2027-01-10")
    test_outcome = fees_ageing.fees_ageing(repo, as_of="2027-01-01")
    test_buckets = {test_ageing_row["label"]: test_ageing_row["cents"]
               for test_ageing_row in test_outcome["ageing"]["buckets"]}
    assert test_buckets == {"current": 8000, "days_1_30": 1000,
                       "days_31_60": 2000, "days_61_90": 0,
                       "over_90": 4000}
    assert test_outcome["open_balance_cents"] == 15000
    assert test_outcome["stages"]["suspension-referral"]["balance_cents"] == 4000
    assert test_outcome["stages"]["warning"]["balance_cents"] == 1000
    assert test_outcome["escalated_cents"] == 7000


def test_ageing_team_filter(repo: Repository) -> None:
    test_filter_setup = league_setup(repo)
    issued_invoice(repo, test_filter_setup, 5000, "2026-09-01")
    test_beta = test_filter_setup["teams"][1]
    issued_invoice(repo, test_filter_setup, 7000, "2026-09-01",
                   team_id=int(test_beta["id"]), description="Beta fee")
    test_outcome = fees_ageing.fees_ageing(
        repo, as_of="2027-01-01", team_id=int(test_beta["id"]))
    assert test_outcome["open_balance_cents"] == 7000
    assert test_outcome["stages"]["suspension-referral"]["invoices"] == 1
