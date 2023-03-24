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


def test_roster_maximum_enforced(repo: Repository) -> None:
    setup = league_setup(repo)
    team = setup["teams"][0]  # roster_max 4 in factories
    for index in range(4):
        player = make_player(repo, f"Player {index}")
        register_approved(repo, int(player["id"]), int(team["id"]))
    extra = make_player(repo, "Player Extra")
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=int(extra["id"]), team_id=int(team["id"]),
        on=domain_eligibility.parse_date("2026-08-20"),
    )
    assert reasons == ["roster full at 4"]
    status = domain_eligibility.roster_status(
        repo, int(team["id"]), season_id=int(setup["season"]["id"])
    )
    assert status["approved"] == 4 and status["places_left"] == 0
    assert status["meets_minimum"] is True


def test_youth_consent_required_to_approve(repo: Repository) -> None:
    setup = league_setup(repo)
    repo.update("division", int(setup["division"]["id"]), {"min_age": 10, "max_age": 16},
                actor=ACTOR, at=AT)
    young = make_player(repo, "Young One", date_of_birth="2012-05-01")
    registration = domain_eligibility.register_player(
        repo, player_id=int(young["id"]), team_id=int(setup["teams"][0]["id"]),
        registered_on="2026-08-15", actor=ACTOR, at=AT, consent_recorded=False,
    )
    with pytest.raises(RefusalError) as caught:
        domain_eligibility.decide_registration(
            repo, int(registration["id"]), approve=True, actor=ACTOR, at=AT
        )
    assert caught.value.code == "consent_missing"


def test_reject_and_release_paths(repo: Repository) -> None:
    setup = league_setup(repo)
    team = setup["teams"][0]
    first = make_player(repo, "First Choice")
    registration = domain_eligibility.register_player(
        repo, player_id=int(first["id"]), team_id=int(team["id"]),
        registered_on="2026-08-15", actor=ACTOR, at=AT,
    )
    rejected = domain_eligibility.decide_registration(
        repo, int(registration["id"]), approve=False, actor=ACTOR, at=AT,
        reason="incomplete paperwork",
    )
    assert rejected["status"] == "rejected"
    second = make_player(repo, "Second Choice")
    approved = register_approved(repo, int(second["id"]), int(team["id"]))
    released = domain_eligibility.release_player(
        repo, int(approved["id"]), actor=ACTOR, at=AT, reason="moved away"
    )
    assert released["status"] == "released"
    assert repo.get("team", int(team["id"]))["registered_players"] == 0


def test_suspended_player_cannot_register(repo: Repository) -> None:
    setup = league_setup(repo)
    player = make_player(repo, "Banned Player")
    repo.create("suspension", {
        "player_id": player["id"], "starts_on": "2026-08-01",
        "ends_on": "2026-09-01", "matches_banned": 2, "reason": "violent conduct",
    }, actor=ACTOR, at=AT, status="active")
    reasons = domain_eligibility.eligibility_reasons(
        repo, player_id=int(player["id"]), team_id=int(setup["teams"][0]["id"]),
        on=domain_eligibility.parse_date("2026-08-15"),
    )
    assert reasons == ["player is suspended on that date"]
