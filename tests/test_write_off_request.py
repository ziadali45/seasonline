"""Write-off request entity: spec, migration and lifecycle guards."""

from pathlib import Path

from seasonline.cli_registry import all_verbs
from seasonline.repository import Repository
from seasonline.specs import entity
from seasonline.store import MIGRATIONS, Store
from tests.factories import ACTOR, AT, issued_invoice, refused


def test_write_off_spec_declares_approval_shape() -> None:
    spec = entity("write-off-request")
    assert (spec.table, spec.domain_managed) == ("write_off_requests", True)
    assert spec.statuses == ("requested", "approved", "rejected", "applied")
    assert spec.allowed_transitions("requested") == ("approved", "rejected")
    assert spec.allowed_transitions("approved") == ("applied",)
    assert spec.allowed_transitions("applied") == ()
    amount = spec.field_map()["amount_cents"]
    assert (amount.kind, amount.required, amount.minimum) == ("cents", True, 1)
    refs = {f.name: f.ref for f in spec.fields if f.kind == "ref"}
    assert refs == {"invoice_id": "invoice", "credit_note_id": "credit-note"}


def test_write_off_generic_verbs_exist_once() -> None:
    names = [leaf.name for leaf in all_verbs()]
    write_off = sorted(name for name in names
                       if name.startswith("write-off-request "))
    assert write_off == ["write-off-request add", "write-off-request list",
                         "write-off-request show",
                         "write-off-request transition",
                         "write-off-request update"]
    assert len(names) == len(set(names)) == 413  # write-off verb census


def test_migration_eight_creates_write_off_table(tmp_path: Path) -> None:
    assert (8, "write-off request table") in [m[:2] for m in MIGRATIONS]
    with Store.open(tmp_path / "writeoff.db") as write_off_store:
        assert write_off_store.schema_version() == MIGRATIONS[-1][0]
        pragma = write_off_store.query("PRAGMA table_info(write_off_requests)")
    assert [str(col["name"]) for col in pragma] == [
        "id", "status", "created_at", "updated_at", "invoice_id",
        "amount_cents", "reason", "requested_by", "requested_on",
        "decided_by", "decided_on", "decision_notes", "credit_note_id"]


def test_write_off_transition_is_domain_managed(repo: Repository, setup: dict) -> None:
    invoice = issued_invoice(repo, setup, 10000, "2026-09-01")
    request = repo.create(
        "write-off-request",
        {"invoice_id": int(invoice["id"]), "amount_cents": 4000,
         "reason": "hardship", "requested_by": "treasurer",
         "requested_on": "2026-09-10"},
        actor=ACTOR, at=AT, status="requested")
    assert (request["status"], request["amount_cents"]) == ("requested", 4000)
    with refused("domain_managed_transition", message="write-off-request"):
        repo.transition("write-off-request", int(request["id"]), "approved", actor=ACTOR, at=AT)


def test_write_off_partial_approval_applies_credit(repo: Repository, setup: dict) -> None:
    from tests.factories import write_off_decide, write_off_request

    invoice = issued_invoice(repo, setup, 10000, "2026-09-01")
    request = write_off_request(repo, invoice)
    outcome = write_off_decide(repo, request, notes="committee agreed")
    assert (outcome["applied_cents"], outcome["remaining_cents"]) == (4000, 6000)
    assert outcome["request"]["status"] == "applied"
    assert outcome["request"]["decided_by"] == "chair"
    assert outcome["credit_note"]["amount_cents"] == 4000
    settled = outcome["invoice"]
    assert (settled["balance_cents"], settled["credited_cents"]) == (6000, 4000)
    assert settled["status"] in ("issued", "overdue", "part-paid")


def test_write_off_full_approval_marks_invoice_written_off(repo: Repository, setup: dict) -> None:
    from tests.factories import write_off_decide, write_off_request

    invoice = issued_invoice(repo, setup, 7500, "2026-09-01")
    request = write_off_request(repo, invoice, amount_cents=7500)
    outcome = write_off_decide(repo, request)
    assert outcome["invoice"]["status"] == "written-off"
    assert outcome["invoice"]["balance_cents"] == 0
    assert outcome["remaining_cents"] == 0


def test_write_off_rejection_and_separation(repo: Repository, setup: dict) -> None:
    from tests.factories import write_off_decide, write_off_request

    invoice = issued_invoice(repo, setup, 9000, "2026-09-01")
    request = write_off_request(repo, invoice)
    with refused("write_off_blocked", message="approver_same_as_requester"):
        write_off_decide(repo, request, decided_by="treasurer")
    outcome = write_off_decide(repo, request, approve=False,
                               notes="insufficient evidence")
    assert outcome["request"]["status"] == "rejected"
    assert outcome["credit_note"] is None
    assert outcome["invoice"]["balance_cents"] == 9000
    with refused("write_off_not_requested"):
        write_off_decide(repo, request)


def test_write_off_request_blockers(repo: Repository, setup: dict) -> None:
    from tests.factories import write_off_request

    invoice = issued_invoice(repo, setup, 5000, "2026-09-01")
    with refused("write_off_blocked", message="amount_exceeds_balance"):
        write_off_request(repo, invoice, amount_cents=5001)
    write_off_request(repo, invoice, amount_cents=1000)
    with refused("write_off_blocked", message="open_request_exists:1"):
        write_off_request(repo, invoice, amount_cents=1000)


def test_write_off_and_settlement_verbs_through_cli(
        repo: Repository, setup: dict, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json, issued_invoice

    invoice = issued_invoice(repo, setup, 9000, "2026-09-01")
    settlement_db = str(db_path)
    plan = cli_json(capsys, settlement_db, "fees", "settlement-plan",
                    "--count", "3", "--first-due", "2026-10-01",
                    "--as-of", "2026-09-15",
                    "--team-id", str(setup["teams"][0]["id"]))
    assert (plan["total_cents"], plan["catch_up_cents"]) == (9000, 3000)
    request_args = ("invoice", "write-off-request",
                    "--invoice-id", str(invoice["id"]), "--amount", "40.00",
                    "--reason", "hardship", "--requested-by", "treasurer",
                    "--requested-on", "2026-09-10")
    assert "role_forbidden" in cli_fails(
        capsys, settlement_db, 1, *request_args, role="operator")
    request = cli_json(capsys, settlement_db, *request_args)
    assert (request["status"], request["amount_cents"]) == ("requested", 4000)
    outcome = cli_json(capsys, settlement_db, "write-off", "decide",
                       "--request-id", str(request["id"]),
                       "--decided-by", "chair", "--decided-on", "2026-09-12",
                       "--notes", "agreed")
    assert outcome["request"]["status"] == "applied"
    assert outcome["remaining_cents"] == 5000
    assert outcome["invoice"]["balance_cents"] == 5000


def test_write_off_queue_totals_and_age(repo: Repository, setup: dict) -> None:
    from seasonline.writeoff_workflow import write_off_queue
    from tests.factories import write_off_decide, write_off_request

    first = issued_invoice(repo, setup, 9000, "2026-09-01")
    second = issued_invoice(repo, setup, 5000, "2026-09-01")
    write_off_request(repo, first, amount_cents=3000,
                      requested_on="2026-09-10")
    decided = write_off_request(repo, second, amount_cents=1000,
                                requested_on="2026-09-12")
    queue = write_off_queue(repo, as_of="2026-09-20",
                            season_id=int(setup["season"]["id"]))
    assert (queue["pending_count"], queue["pending_cents"]) == (2, 4000)
    assert (queue["requested_count"], queue["approved_count"]) == (2, 0)
    assert (queue["oldest_requested_on"], queue["max_age_days"]) == (
        "2026-09-10", 10)
    assert [row["team"] for row in queue["requests"]] == ["Alpha", "Alpha"]
    write_off_decide(repo, decided)
    after = write_off_queue(repo, as_of="2026-09-20")
    assert (after["pending_count"], after["pending_cents"]) == (1, 3000)


def test_write_off_queue_through_cli(repo: Repository, setup: dict,
                                     db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json, write_off_request

    first_invoice = issued_invoice(repo, setup, 9000, "2026-09-01")
    second_invoice = issued_invoice(repo, setup, 5000, "2026-09-01")
    write_off_request(repo, first_invoice, amount_cents=3000,
                      requested_on="2026-09-10")
    write_off_request(repo, second_invoice, amount_cents=1000,
                      requested_on="2026-09-12")
    queue_db = str(db_path)
    queue = cli_json(capsys, queue_db, "write-off", "queue", "--as-of", "2026-09-20",
                     "--season-id", str(setup["season"]["id"]))
    assert (queue["pending_count"], queue["pending_cents"]) == (2, 4000)
    assert [row["amount_cents"] for row in queue["requests"]] == [3000, 1000]
    assert [row["age_days"] for row in queue["requests"]] == [10, 8]
    empty_season = cli_json(capsys, queue_db, "write-off", "queue",
                            "--as-of", "2026-09-20", "--season-id", "999")
    assert (empty_season["pending_count"], empty_season["requests"]) == (0, [])
    bad_day_err = cli_fails(capsys, queue_db, 2, "write-off", "queue",
                            "--as-of", "20-09-2026")
    assert "date_format" in bad_day_err


def test_write_off_queue_normalizes_padded_as_of(
        repo: Repository, setup: dict) -> None:
    from seasonline.writeoff_workflow import write_off_queue
    from tests.factories import write_off_request

    padded_invoice = issued_invoice(repo, setup, 7000, "2026-09-01")
    write_off_request(repo, padded_invoice, amount_cents=2000,
                      requested_on="2026-09-10")
    padded_queue = write_off_queue(repo, as_of=" 2026-09-20 ")
    assert padded_queue["as_of"] == "2026-09-20"
    assert padded_queue["max_age_days"] == 10
    assert padded_queue["pending_cents"] == 2000
