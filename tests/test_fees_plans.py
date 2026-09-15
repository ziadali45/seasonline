"""Payment-plan status: FIFO cover, missed instalments, completion."""

from seasonline import fees_plans
from seasonline.repository import Repository
from tests.factories import (
    issued_invoice,
    league_setup,
    refused,
    reschedule_invoice_plan,
    team_payment,
)


def _status(repo: Repository, invoice: dict, as_of: str) -> dict:
    return fees_plans.plan_status(
        repo, int(invoice["id"]), count=3, first_due="2026-09-01", as_of=as_of)


def test_plan_status_missed_and_catch_up(repo: Repository) -> None:
    plan_setup = league_setup(repo)
    plan_invoice = issued_invoice(repo, plan_setup, 10001, "2026-09-01")
    team_payment(repo, plan_setup, 4000, invoice_id=int(plan_invoice["id"]))
    status = _status(repo, plan_invoice, "2026-11-15")
    rows = status["instalments"]
    assert [row["amount_cents"] for row in rows] == [3334, 3334, 3333]
    assert [row["status"] for row in rows] == ["paid", "missed", "missed"]
    assert rows[1]["paid_cents"] == 666 and rows[1]["owing_cents"] == 2668
    assert status["missed_count"] == 2
    assert status["catch_up_cents"] == 6001
    assert status["next_due_on"] == "2026-10-01"
    assert status["complete"] is False


def test_plan_status_completes_when_covered(repo: Repository) -> None:
    done_setup = league_setup(repo)
    done_invoice = issued_invoice(repo, done_setup, 10001, "2026-09-01")
    team_payment(repo, done_setup, 10001, invoice_id=int(done_invoice["id"]))
    status = _status(repo, done_invoice, "2026-12-01")
    assert status["complete"] is True
    assert status["missed_count"] == 0 and status["catch_up_cents"] == 0
    assert status["next_due_on"] is None
    assert status["balance_cents"] == 0


def test_reschedule_remaining_balance(repo: Repository) -> None:
    resched_setup = league_setup(repo)
    resched_invoice = issued_invoice(repo, resched_setup, 10001, "2026-09-01")
    team_payment(repo, resched_setup, 4000, invoice_id=int(resched_invoice["id"]))
    outcome = reschedule_invoice_plan(repo, resched_invoice)
    assert outcome["catch_up_cents"] == 6001
    assert outcome["rescheduled_cents"] == 6001
    assert outcome["total_cents"] == 6001
    assert [row["amount_cents"] for row in outcome["instalments"]] == [
        1501, 1500, 1500, 1500]
    with refused("plan_reschedule_past"):
        reschedule_invoice_plan(repo, resched_invoice,
                                new_first_due="2026-11-01")
    team_payment(repo, resched_setup, 6001, invoice_id=int(resched_invoice["id"]))
    with refused("plan_already_complete"):
        reschedule_invoice_plan(repo, resched_invoice)


def test_plan_status_is_read_only(repo: Repository) -> None:
    setup = league_setup(repo)
    invoice = issued_invoice(repo, setup, 10001, "2026-09-01")
    before = repo.get("invoice", int(invoice["id"]))
    audits = repo.store.scalar_int("SELECT COUNT(*) FROM audit_log")
    _status(repo, invoice, "2026-11-15")
    after = repo.get("invoice", int(invoice["id"]))
    assert after["updated_at"] == before["updated_at"]
    assert repo.store.scalar_int("SELECT COUNT(*) FROM audit_log") == audits
