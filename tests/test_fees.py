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
    invoices = team_fees(repo, fee_schedule(repo, setup3))
    assert len(invoices) == 3
    for invoice in invoices:
        assert invoice["status"] == "issued"
        assert invoice["total_cents"] == 10001
        assert invoice["balance_cents"] == 10001
        assert invoice["due_on"] == "2026-08-15"
        lines = repo.list_rows(
            "invoice-line", filters={"invoice_id": int(invoice["id"])},
            order_by="id")
        assert [line["amount_cents"] for line in lines] == [3334, 3334, 3333]


def test_generate_team_fees_idempotent(repo: Repository, setup: dict) -> None:
    schedule = fee_schedule(repo, setup)
    assert len(team_fees(repo, schedule)) == 2
    assert team_fees(repo, schedule, "2026-08-02") == []
    assert repo.count("invoice") == 2


def test_invoice_lifecycle_refusals(repo: Repository, setup: dict) -> None:
    with refused("invoice_party", InputError):
        create_invoice(repo, setup, description="No party")
    kit_invoice = create_invoice(
        repo, setup, description="Kit deposit",
        team_id=int(setup["teams"][0]["id"]))
    assert kit_invoice["due_on"] == "2026-08-31"  # default 30 days
    with refused("invoice_empty"):
        issue_invoice(repo, kit_invoice)
    shirt_line = add_invoice_line(repo, kit_invoice, description="Shirts",
                                  quantity=12, unit_cents=2500)
    assert shirt_line["amount_cents"] == 30000
    issued_kit = issue_invoice(repo, kit_invoice)
    assert issued_kit["status"] == "issued"
    assert issued_kit["total_cents"] == 30000


def test_generate_player_fees(repo: Repository, setup: dict, alpha: dict,
                              beta: dict) -> None:
    for team, names in ((alpha, ("Alex Star", "Ben Other")),
                        (beta, ("Carl Third",))):
        for name in names:
            register_approved(repo, int(make_player(repo, name)["id"]),
                              int(team["id"]))
    player_schedule = fee_schedule(
        repo, setup, applies_to="player", amount_cents=5000, instalments=1)
    player_invoices = player_fees(repo, player_schedule)
    assert len(player_invoices) == 3
    assert all(inv["total_cents"] == 5000 for inv in player_invoices)
    assert {inv["description"] for inv in player_invoices} == {
        "Team entry - Alex Star", "Team entry - Ben Other",
        "Team entry - Carl Third"}
    assert player_fees(repo, player_schedule, "2026-08-02") == []
    with refused("schedule_not_team"):
        team_fees(repo, player_schedule)
