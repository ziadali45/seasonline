"""Season fee roll-up: team vs player, player-to-team, unassigned."""

from seasonline import fees_rollup
from seasonline.repository import Repository
from tests.factories import (
    issued_invoice,
    league_setup,
    make_player,
    register_approved,
    team_payment,
)


def test_rollup_reconciles_team_and_player(repo: Repository) -> None:
    roll_setup = league_setup(repo)
    season_id = int(roll_setup["season"]["id"])
    issued_invoice(repo, roll_setup, 10000, "2026-09-01")
    player = make_player(repo, "Roll Player")
    register_approved(repo, int(player["id"]),
                      int(roll_setup["teams"][0]["id"]))
    issued_invoice(repo, roll_setup, 3000, "2026-09-01",
                   team_id=None, player_id=int(player["id"]),
                   description="Player fee")
    stray = make_player(repo, "Stray Player")
    issued_invoice(repo, roll_setup, 2000, "2026-09-01",
                   team_id=None, player_id=int(stray["id"]),
                   description="Stray fee")
    team_payment(repo, roll_setup, 4000)
    outcome = fees_rollup.season_fee_rollup(
        repo, season_id=season_id, as_of="2026-10-01")
    assert outcome["team_totals"]["billed_cents"] == 10000
    assert outcome["player_totals"]["billed_cents"] == 5000
    assert outcome["season_totals"]["billed_cents"] == 15000
    assert outcome["season_totals"]["paid_cents"] == 4000
    assert outcome["season_totals"]["balance_cents"] == 11000
    assert outcome["unassigned_players"]["billed_cents"] == 2000
    alpha = outcome["teams"][0]
    assert alpha["team_name"] == "Alpha"
    assert alpha["combined"]["billed_cents"] == 13000
    assert alpha["players"]["billed_cents"] == 3000
    assert alpha["combined"]["overdue_cents"] == 9000
