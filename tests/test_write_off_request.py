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
    assert len(names) == len(set(names)) == 352


def test_migration_eight_creates_write_off_table(tmp_path: Path) -> None:
    assert MIGRATIONS[-1][:2] == (8, "write-off request table")
    with Store.open(tmp_path / "writeoff.db") as write_off_store:
        assert write_off_store.schema_version() == 8
        pragma = write_off_store.query("PRAGMA table_info(write_off_requests)")
    assert [str(col["name"]) for col in pragma] == [
        "id", "status", "created_at", "updated_at", "invoice_id",
        "amount_cents", "reason", "requested_by", "requested_on",
        "decided_by", "decided_on", "decision_notes", "credit_note_id"]


def test_write_off_transition_is_domain_managed(
        repo: Repository, setup: dict) -> None:
    invoice = issued_invoice(repo, setup, 10000, "2026-09-01")
    request = repo.create(
        "write-off-request",
        {"invoice_id": int(invoice["id"]), "amount_cents": 4000,
         "reason": "hardship", "requested_by": "treasurer",
         "requested_on": "2026-09-10"},
        actor=ACTOR, at=AT, status="requested")
    assert (request["status"], request["amount_cents"]) == ("requested", 4000)
    with refused("domain_managed_transition", message="write-off-request"):
        repo.transition("write-off-request", int(request["id"]), "approved",
                        actor=ACTOR, at=AT)
