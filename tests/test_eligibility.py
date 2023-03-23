import pytest

from seasonline import domain_eligibility
from seasonline.errors import RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_player, register_approved


def test_register_and_approve_updates_squad(repo: Repository) -> None:
    setup = league_setup(repo)
    team = setup["teams"][0]
    player = make_player(repo, "Alex Star")
    registration = domain_eligibility.register_player(
        repo, player_id=int(player["id"]), team_id=int(team["id"]),
        registered_on="2026-08-15", actor=ACTOR, at=AT, shirt_number=9,
    )
    assert registration["status"] == "pending"
    approved = domain_eligibility.decide_registration(
        repo, int(registration["id"]), approve=True, actor=ACTOR, at=AT
    )
    assert approved["status"] == "approved"
    squad = domain_eligibility.squad(
        repo, int(team["id"]), season_id=int(setup["season"]["id"])
    )
    assert [(row["full_name"], row["shirt_number"]) for row in squad] == [("Alex Star", 9)]
    assert repo.get("team", int(team["id"]))["registered_players"] == 1


def test_registration_outside_window_refused_with_reasons(repo: Repository) -> None:
    setup = league_setup(repo)
    player = make_player(repo, "Early Bird")
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=int(player["id"]), team_id=int(setup["teams"][0]["id"]),
        on=domain_eligibility.parse_date("2026-06-01"),
    )
    assert reasons == ["registration opens 2026-07-01"]
    with pytest.raises(RefusalError) as caught:
        domain_eligibility.register_player(
            repo, player_id=int(player["id"]),
            team_id=int(setup["teams"][0]["id"]),
            registered_on="2026-10-01", actor=ACTOR, at=AT,
        )
    assert caught.value.code == "registration_ineligible"
    assert "closed 2026-09-30" in caught.value.message


def test_age_band_uses_season_start(repo: Repository) -> None:
    setup = league_setup(repo)
    division = setup["division"]
    repo.update("division", int(division["id"]), {"max_age": 18}, actor=ACTOR, at=AT)
    old = make_player(repo, "Old Pro", date_of_birth="2000-01-01")
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=int(old["id"]), team_id=int(setup["teams"][0]["id"]),
        on=domain_eligibility.parse_date("2026-08-15"),
    )
    assert reasons == ["age 26 above division maximum 18"]


def test_double_registration_and_shirt_clash(repo: Repository) -> None:
    setup = league_setup(repo)
    alpha, beta = setup["teams"]
    player = make_player(repo, "Alex Star")
    register_approved(repo, int(player["id"]), int(alpha["id"]), shirt_number=9)
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=int(player["id"]), team_id=int(beta["id"]),
        on=domain_eligibility.parse_date("2026-08-20"),
    )
    assert reasons == ["already registered with Alpha this season"]
    other = make_player(repo, "Ben Other")
    with pytest.raises(RefusalError) as caught:
        domain_eligibility.register_player(
            repo, player_id=int(other["id"]), team_id=int(alpha["id"]),
            registered_on="2026-08-20", actor=ACTOR, at=AT, shirt_number=9,
        )
    assert caught.value.code == "shirt_taken"
