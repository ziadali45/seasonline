import pytest

from seasonline import domain_fees
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup


def _schedule(repo: Repository, setup: dict, **overrides: object) -> dict:
    payload: dict = {
        "season_id": setup["season"]["id"], "name": "Team entry",
        "amount_cents": 10001, "due_days": 14, "instalments": 3,
        "late_fee_basis_points": 500,
    }
    payload.update(overrides)
    return repo.create("fee-schedule", payload, actor=ACTOR, at=AT, status="active")


def test_generate_team_fees_exact_instalments(repo: Repository) -> None:
    setup = league_setup(repo, ("Alpha", "Beta", "Gamma"))
    schedule = _schedule(repo, setup)
    invoices = domain_fees.generate_team_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-01",
        actor=ACTOR, at=AT,
    )
    assert len(invoices) == 3
    for invoice in invoices:
        assert invoice["status"] == "issued"
        assert invoice["total_cents"] == 10001
        assert invoice["balance_cents"] == 10001
        assert invoice["due_on"] == "2026-08-15"
        lines = repo.list_rows(
            "invoice-line", filters={"invoice_id": int(invoice["id"])},
            order_by="id",
        )
        assert [line["amount_cents"] for line in lines] == [3334, 3334, 3333]


def test_generate_team_fees_idempotent(repo: Repository, setup: dict) -> None:
    schedule = _schedule(repo, setup)
    first = domain_fees.generate_team_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-01",
        actor=ACTOR, at=AT,
    )
    second = domain_fees.generate_team_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-02",
        actor=ACTOR, at=AT,
    )
    assert len(first) == 2
    assert second == []
    assert repo.count("invoice") == 2


def test_invoice_lifecycle_refusals(repo: Repository, setup: dict) -> None:
    with pytest.raises(InputError) as caught:
        domain_fees.create_invoice(
            repo, season_id=int(setup["season"]["id"]), issued_on="2026-08-01",
            description="No party", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "invoice_party"
    invoice = domain_fees.create_invoice(
        repo, season_id=int(setup["season"]["id"]),
        team_id=int(setup["teams"][0]["id"]), issued_on="2026-08-01",
        description="Kit deposit", actor=ACTOR, at=AT,
    )
    assert invoice["due_on"] == "2026-08-31"  # default 30 days
    with pytest.raises(RefusalError) as caught:
        domain_fees.issue_invoice(
            repo, int(invoice["id"]), actor=ACTOR, at=AT, as_of="2026-08-01"
        )
    assert caught.value.code == "invoice_empty"
    line = domain_fees.add_invoice_line(
        repo, int(invoice["id"]), description="Shirts", quantity=12,
        unit_cents=2500, actor=ACTOR, at=AT,
    )
    assert line["amount_cents"] == 30000
    issued = domain_fees.issue_invoice(
        repo, int(invoice["id"]), actor=ACTOR, at=AT, as_of="2026-08-01"
    )
    assert issued["status"] == "issued"
    assert issued["total_cents"] == 30000


def test_generate_player_fees(repo: Repository, setup: dict) -> None:
    from tests.factories import make_player, register_approved

    alpha, beta = setup["teams"]
    for team, names in ((alpha, ("Alex Star", "Ben Other")),
                        (beta, ("Carl Third",))):
        for name in names:
            player = make_player(repo, name)
            register_approved(repo, int(player["id"]), int(team["id"]))
    schedule = _schedule(
        repo, setup, applies_to="player", amount_cents=5000, instalments=1,
    )
    invoices = domain_fees.generate_player_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-01",
        actor=ACTOR, at=AT,
    )
    assert len(invoices) == 3
    assert all(invoice["total_cents"] == 5000 for invoice in invoices)
    assert {invoice["description"] for invoice in invoices} == {
        "Team entry - Alex Star", "Team entry - Ben Other",
        "Team entry - Carl Third",
    }
    again = domain_fees.generate_player_fees(
        repo, fee_schedule_id=int(schedule["id"]), issued_on="2026-08-02",
        actor=ACTOR, at=AT,
    )
    assert again == []
    with pytest.raises(RefusalError) as caught:
        domain_fees.generate_team_fees(
            repo, fee_schedule_id=int(schedule["id"]),
            issued_on="2026-08-01", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "schedule_not_team"
