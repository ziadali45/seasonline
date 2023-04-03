import pytest

from seasonline import domain_discipline
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, league_setup, make_player


def _case(repo: Repository, offence: str = "violent-conduct") -> tuple[dict, dict]:
    setup = league_setup(repo)
    player = make_player(repo, "Hot Head")
    case = domain_discipline.report_case(
        repo, offence=offence, reported_on="2026-09-06", actor=ACTOR, at=AT,
        player_id=int(player["id"]), team_id=int(setup["teams"][0]["id"]),
    )
    return setup, case | {"player_id": player["id"]}


def test_report_needs_subject(repo: Repository) -> None:
    with pytest.raises(InputError) as caught:
        domain_discipline.report_case(
            repo, offence="dissent", reported_on="2026-09-06",
            actor=ACTOR, at=AT,
        )
    assert caught.value.code == "case_subject"


def test_decide_applies_default_ban_and_fine(repo: Repository) -> None:
    _setup, case = _case(repo)
    domain_discipline.charge_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, hearing_on="2026-09-10"
    )
    outcome = domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10",
        fine_cents=5000,
    )
    assert outcome["matches_banned"] == 3  # violent-conduct default
    suspension = outcome["suspension"]
    assert suspension is not None and suspension["status"] == "active"
    assert suspension["starts_on"] == "2026-09-10"
    fine = outcome["fine"]
    assert fine is not None and fine["amount_cents"] == 5000
    assert fine["status"] == "imposed"
    banned = domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-12"
    )
    assert banned is not None and banned["matches_banned"] == 3
    assert domain_discipline.player_banned_on(
        repo, int(case["player_id"]), on="2026-09-01"
    ) is None


def test_decide_explicit_ban_and_deduction(repo: Repository) -> None:
    setup, case = _case(repo, offence="ineligible-player")
    outcome = domain_discipline.decide_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10",
        matches_banned=0, points_deducted=3,
    )
    assert outcome["suspension"] is None
    decided = repo.get("discipline-case", int(case["id"]))
    assert decided["points_deducted"] == 3
    assert decided["team_id"] == setup["teams"][0]["id"]


def test_dismiss_and_closed_case_refusals(repo: Repository) -> None:
    _setup, case = _case(repo, offence="dissent")
    dismissed = domain_discipline.dismiss_case(
        repo, int(case["id"]), actor=ACTOR, at=AT, reason="mistaken identity"
    )
    assert dismissed["status"] == "dismissed"
    with pytest.raises(RefusalError) as caught:
        domain_discipline.decide_case(
            repo, int(case["id"]), actor=ACTOR, at=AT, decided_on="2026-09-10"
        )
    assert caught.value.code == "case_not_decidable"
