"""Fee generation: exact instalments, idempotence, invoice lifecycle."""

from seasonline.errors import InputError
from seasonline.repository import Repository
from tests.factories import (
    add_invoice_line,
    create_invoice,
    fee_schedule,
    issue_invoice,
    make_player,
    player_fees,
    refused,
    register_approved,
    team_fees,
)


def test_generate_team_fees_exact_instalments(repo: Repository, setup3: dict) -> None:
    test_invoices = team_fees(repo, fee_schedule(repo, setup3))
    assert len(test_invoices) == 3
    for test_invoice in test_invoices:
        assert test_invoice["status"] == "issued"
        assert test_invoice["total_cents"] == 10001
        assert test_invoice["balance_cents"] == 10001
        assert test_invoice["due_on"] == "2026-08-15"
        test_lines = repo.list_rows(
            "invoice-line", filters={"invoice_id": int(test_invoice["id"])},
            order_by="id")
        assert [test_line["amount_cents"] for test_line in test_lines] == [3334, 3334, 3333]


def test_generate_team_fees_idempotent(repo: Repository, setup: dict) -> None:
    test_schedule = fee_schedule(repo, setup)
    assert len(team_fees(repo, test_schedule)) == 2
    assert team_fees(repo, test_schedule, "2026-08-02") == []
    assert repo.count("invoice") == 2


def test_invoice_lifecycle_refusals(repo: Repository, setup: dict) -> None:
    with refused("invoice_party", InputError):
        create_invoice(repo, setup, description="No party")
    test_kit_invoice = create_invoice(
        repo, setup, description="Kit deposit",
        team_id=int(setup["teams"][0]["id"]))
    assert test_kit_invoice["due_on"] == "2026-08-31"  # default 30 days
    with refused("invoice_empty"):
        issue_invoice(repo, test_kit_invoice)
    test_shirt_line = add_invoice_line(repo, test_kit_invoice, description="Shirts",
                                  quantity=12, unit_cents=2500)
    assert test_shirt_line["amount_cents"] == 30000
    test_issued_kit = issue_invoice(repo, test_kit_invoice)
    assert test_issued_kit["status"] == "issued"
    assert test_issued_kit["total_cents"] == 30000


def test_generate_player_fees(repo: Repository, setup: dict, alpha: dict, beta: dict) -> None:
    for test_team, test_names in ((alpha, ("Alex Star", "Ben Other")),
                        (beta, ("Carl Third",))):
        for test_name in test_names:
            register_approved(repo, int(make_player(repo, test_name)["id"]),
                              int(test_team["id"]))
    test_player_schedule = fee_schedule(
        repo, setup, applies_to="player", amount_cents=5000, instalments=1)
    test_player_invoices = player_fees(repo, test_player_schedule)
    assert len(test_player_invoices) == 3
    assert all(test_inv["total_cents"] == 5000 for test_inv in test_player_invoices)
    assert {test_inv["description"] for test_inv in test_player_invoices} == {
        "Team entry - Alex Star", "Team entry - Ben Other",
        "Team entry - Carl Third"}
    assert player_fees(repo, test_player_schedule, "2026-08-02") == []
    with refused("schedule_not_team"):
        team_fees(repo, test_player_schedule)
