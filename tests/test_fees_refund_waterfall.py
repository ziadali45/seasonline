"""Pure refund waterfall: order, exact slices, blockers, property."""

import random

from seasonline.fees_refund_waterfall import RefundSource, refund_waterfall
from tests.factories import refusal_batch

SOURCES = (
    RefundSource("alloc-old", 1, 10, "allocated", 4000, "2026-08-01"),
    RefundSource("unalloc-new", 2, None, "unallocated", 1500, "2026-09-01"),
    RefundSource("alloc-new", 2, 11, "allocated", 3000, "2026-09-01"),
    RefundSource("unalloc-old", 1, None, "unallocated", 500, "2026-08-01"),
)


def test_refund_waterfall_exact_order_and_slices() -> None:
    refund_verdict = refund_waterfall(6000, SOURCES)
    assert refund_verdict.ok and refund_verdict.available_cents == 9000
    assert [(s.source_id, s.amount_cents, s.remaining_cents)
            for s in refund_verdict.slices] == [
        ("unalloc-old", 500, 0), ("unalloc-new", 1500, 0),
        ("alloc-new", 3000, 0), ("alloc-old", 1000, 3000)]


def test_refund_waterfall_blockers() -> None:
    over = refund_waterfall(9001, SOURCES)
    assert over.blockers == ("refund_exceeds_available:9001>9000",)
    assert over.slices == ()
    assert refund_waterfall(1, ()).blockers == (
        "no_refund_sources", "refund_exceeds_available:1>0")


def test_refund_waterfall_input_refusals() -> None:
    with refusal_batch("refund_waterfall_input_refusals") as case:
        case('refund_amount', lambda: refund_waterfall(0, SOURCES))
        case("refund_kind", lambda: refund_waterfall(1, (
            RefundSource("x", 1, None, "cash", 100, "2026-08-01"),)))
        case("refund_source", lambda: refund_waterfall(1, SOURCES + SOURCES[:1]))
        case('refund_available',
             lambda: refund_waterfall(
                 1,
                 (RefundSource('x', 1, None, 'unallocated', -1, '2026-08-01'),),
             ))


def test_refund_waterfall_property_slices_sum_to_amount() -> None:
    rng = random.Random(20261228)
    for _refund_trial in range(60):
        sources = tuple(RefundSource(
            f"s{n}", n + 1, None if n % 2 else n + 10,
            "unallocated" if n % 2 else "allocated",
            rng.randint(0, 50000), f"2026-0{rng.randint(1, 9)}-15")
            for n in range(rng.randint(1, 6)))
        available = sum(s.available_cents for s in sources)
        if not available:
            continue
        amount = rng.randint(1, available)
        refund_verdict = refund_waterfall(amount, sources)
        assert refund_verdict.ok
        assert sum(s.amount_cents for s in refund_verdict.slices) == amount
        assert all(s.remaining_cents >= 0 for s in refund_verdict.slices)


def test_domain_refund_unwinds_unallocated_then_allocated(repo, setup) -> None:
    from tests.factories import issued_invoice, party_refund, team_payment

    unwind_invoice = issued_invoice(repo, setup, 4000, "2026-09-01")
    team_payment(repo, setup, 5500, invoice_id=int(unwind_invoice["id"]))
    outcome = party_refund(repo, setup, 2500)
    assert [(s["kind"], s["amount_cents"]) for s in outcome["slices"]] == [
        ("unallocated", 1500), ("allocated", 1000)]
    assert outcome["refund_payment"]["status"] == "refunded"
    refunded_invoice = repo.get("invoice", int(unwind_invoice["id"]))
    assert (refunded_invoice["paid_cents"], refunded_invoice["balance_cents"]) == (3000, 1000)


def test_domain_refund_over_available_refused(repo, setup) -> None:
    from tests.factories import issued_invoice, party_refund, refused, team_payment

    capped_invoice = issued_invoice(repo, setup, 4000, "2026-09-01")
    team_payment(repo, setup, 4000, invoice_id=int(capped_invoice["id"]))
    with refused("refund_blocked", message="refund_exceeds_available:4001>4000"):
        party_refund(repo, setup, 4001)
    full = party_refund(repo, setup, 4000)
    assert full["slices"][0]["remaining_cents"] == 0
    fully_refunded_invoice = repo.get("invoice", int(capped_invoice["id"]))
    assert (fully_refunded_invoice["paid_cents"],
            fully_refunded_invoice["balance_cents"]) == (0, 4000)


def test_refund_preview_does_not_unwind(repo, setup) -> None:
    from seasonline.refund_party import refund_preview
    from tests.factories import issued_invoice, team_payment

    previewed_invoice = issued_invoice(repo, setup, 4000, "2026-09-01")
    team_payment(repo, setup, 5500, invoice_id=int(previewed_invoice["id"]))
    preview = refund_preview(repo, amount_cents=2500, team_id=int(setup["teams"][0]["id"]))
    assert preview["ok"] is True
    assert [(s["kind"], s["amount_cents"]) for s in preview["slices"]] == [
        ("unallocated", 1500), ("allocated", 1000)]
    preview_invoice = repo.get("invoice", int(previewed_invoice["id"]))
    assert (preview_invoice["paid_cents"], preview_invoice["balance_cents"]) == (4000, 0)
    over = refund_preview(repo, amount_cents=5501, team_id=int(setup["teams"][0]["id"]))
    assert over["ok"] is False
    assert over["blockers"] == ["refund_exceeds_available:5501>5500"]


def test_party_refund_preview_and_write_through_cli(repo, setup, db_path, capsys) -> None:
    from tests.factories import cli_fails, cli_json, issued_invoice, team_payment

    cli_refund_invoice = issued_invoice(repo, setup, 4000, "2026-09-01")
    team_payment(repo, setup, 5500, invoice_id=int(cli_refund_invoice["id"]))
    refund_db = str(db_path)
    team_id = str(setup["teams"][0]["id"])
    cli_preview = cli_json(capsys, refund_db, "party", "refund", "--amount", "25.00",
                       "--team-id", team_id, "--preview")
    assert cli_preview["ok"] is True
    assert [(slice_row["kind"], slice_row["amount_cents"])
            for slice_row in cli_preview["slices"]] == [("unallocated", 1500), ("allocated", 1000)]
    assert repo.get("invoice", int(cli_refund_invoice["id"]))["paid_cents"] == 4000
    missing_fields_err = cli_fails(
        capsys, refund_db, 2, "party", "refund", "--amount", "25.00",
        "--team-id", team_id)
    assert "refund_fields" in missing_fields_err
    refund_args = ("party", "refund", "--amount", "25.00", "--team-id", team_id,
                   "--refunded-on", "2026-09-20", "--reason", "overpaid")
    refund_operator_err = cli_fails(capsys, refund_db, 1, *refund_args, role="operator")
    assert "role_forbidden" in refund_operator_err
    cli_outcome = cli_json(capsys, refund_db, *refund_args)
    assert cli_outcome["party"] == "Alpha"
    assert cli_outcome["refund_cents"] == 2500
    assert cli_outcome["refund_payment"]["status"] == "refunded"
    settled_invoice = repo.get("invoice", int(cli_refund_invoice["id"]))
    assert (settled_invoice["paid_cents"],
            settled_invoice["balance_cents"]) == (3000, 1000)
    over_preview = cli_json(capsys, refund_db, "party", "refund", "--amount", "99.00",
                            "--team-id", team_id, "--preview")
    assert over_preview["ok"] is False
    assert over_preview["available_cents"] == 3000
