import pytest

from seasonline import domain_workflows
from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import ACTOR, AT, make_player


def test_award_category_winner_validation(
    repo: Repository, setup: dict
) -> None:
    award = repo.create("award", {
        "season_id": setup["season"]["id"], "name": "Player of the Season",
        "category": "player",
    }, actor=ACTOR, at=AT, status="nominated")
    with pytest.raises(InputError) as caught:
        domain_workflows.decide_award(
            repo, int(award["id"]), awarded_on="2027-05-30",
            actor=ACTOR, at=AT, team_id=int(setup["teams"][0]["id"]),
        )
    assert caught.value.code == "award_winner"
    player = make_player(repo, "Alex Star")
    domain_workflows.shortlist_award(
        repo, int(award["id"]), actor=ACTOR, at=AT
    )
    decided = domain_workflows.decide_award(
        repo, int(award["id"]), awarded_on="2027-05-30", actor=ACTOR, at=AT,
        player_id=int(player["id"]), citation="18 goals",
    )
    assert decided["status"] == "awarded"
    assert decided["player_id"] == player["id"]
    with pytest.raises(RefusalError):
        domain_workflows.decide_award(
            repo, int(award["id"]), awarded_on="2027-05-31",
            actor=ACTOR, at=AT, player_id=int(player["id"]),
        )


def test_kit_issue_return_stock(repo: Repository, setup: dict) -> None:
    item = repo.create("kit-item", {
        "team_id": setup["teams"][0]["id"], "description": "Home shirts",
        "item_type": "shirts", "quantity": 15,
    }, actor=ACTOR, at=AT, status="in-stock")
    with pytest.raises(RefusalError) as caught:
        domain_workflows.issue_kit(
            repo, int(item["id"]), quantity=16, actor=ACTOR, at=AT
        )
    assert caught.value.code == "kit_insufficient"
    issued = domain_workflows.issue_kit(
        repo, int(item["id"]), quantity=15, actor=ACTOR, at=AT
    )
    assert issued["quantity"] == 0 and issued["status"] == "issued"
    returned = domain_workflows.return_kit(
        repo, int(item["id"]), quantity=15, actor=ACTOR, at=AT, damaged=2
    )
    assert returned["quantity"] == 13 and returned["status"] == "in-stock"


def test_incident_resolution_required(repo: Repository) -> None:
    incident = repo.create("incident", {
        "occurred_on": "2026-09-05", "severity": "serious",
        "description": "Floodlight failure",
    }, actor=ACTOR, at=AT, status="reported")
    with pytest.raises(InputError):
        domain_workflows.resolve_incident(
            repo, int(incident["id"]), resolution="  ", actor=ACTOR, at=AT
        )
    resolved = domain_workflows.resolve_incident(
        repo, int(incident["id"]), resolution="Generator replaced",
        actor=ACTOR, at=AT,
    )
    assert resolved["status"] == "resolved"
    assert resolved["resolution"] == "Generator replaced"


def test_task_overdue_and_complete(repo: Repository) -> None:
    old = repo.create("task", {
        "title": "Book cup final venue", "due_on": "2026-09-01",
        "assignee": "secretary", "priority": "high",
    }, actor=ACTOR, at=AT, status="open")
    repo.create("task", {
        "title": "Order medals", "due_on": "2026-12-01",
    }, actor=ACTOR, at=AT, status="open")
    rows = domain_workflows.overdue_tasks(repo, as_of="2026-09-11")
    assert len(rows) == 1
    assert rows[0]["title"] == "Book cup final venue"
    assert rows[0]["days_overdue"] == 10
    done = domain_workflows.complete_task(
        repo, int(old["id"]), actor=ACTOR, at=AT
    )
    assert done["status"] == "done"
    assert domain_workflows.overdue_tasks(repo, as_of="2026-09-11") == []


def test_team_award_and_withdrawn_paths(
    repo: Repository, setup: dict
) -> None:
    award = repo.create("award", {
        "season_id": setup["season"]["id"], "name": "Fair Play Award",
        "category": "team",
    }, actor=ACTOR, at=AT, status="nominated")
    with pytest.raises(InputError):
        domain_workflows.decide_award(
            repo, int(award["id"]), awarded_on="2027-05-30",
            actor=ACTOR, at=AT,
        )
    decided = domain_workflows.decide_award(
        repo, int(award["id"]), awarded_on="2027-05-30", actor=ACTOR,
        at=AT, team_id=int(setup["teams"][1]["id"]),
        citation="fewest disciplinary points",
    )
    assert decided["team_id"] == setup["teams"][1]["id"]
    with pytest.raises(RefusalError):
        domain_workflows.shortlist_award(
            repo, int(award["id"]), actor=ACTOR, at=AT
        )


def test_kit_damaged_and_retired_refusals(
    repo: Repository, setup: dict
) -> None:
    item = repo.create("kit-item", {
        "team_id": setup["teams"][0]["id"], "description": "Balls",
        "item_type": "balls", "quantity": 5,
    }, actor=ACTOR, at=AT, status="in-stock")
    with pytest.raises(InputError):
        domain_workflows.return_kit(
            repo, int(item["id"]), quantity=3, actor=ACTOR, at=AT, damaged=4
        )
    with pytest.raises(InputError):
        domain_workflows.issue_kit(
            repo, int(item["id"]), quantity=0, actor=ACTOR, at=AT
        )
    repo.domain_transition("kit-item", int(item["id"]), "retired", ACTOR, AT)
    with pytest.raises(RefusalError) as caught:
        domain_workflows.issue_kit(
            repo, int(item["id"]), quantity=1, actor=ACTOR, at=AT
        )
    assert caught.value.code == "kit_not_issuable"
    with pytest.raises(RefusalError) as caught:
        domain_workflows.return_kit(
            repo, int(item["id"]), quantity=1, actor=ACTOR, at=AT
        )
    assert caught.value.code == "kit_retired"


def test_task_complete_twice_refused(repo: Repository) -> None:
    task = repo.create("task", {"title": "Print programmes"},
                       actor=ACTOR, at=AT, status="in-progress")
    assert domain_workflows.complete_task(
        repo, int(task["id"]), actor=ACTOR, at=AT
    )["status"] == "done"
    with pytest.raises(RefusalError) as caught:
        domain_workflows.complete_task(
            repo, int(task["id"]), actor=ACTOR, at=AT
        )
    assert caught.value.code == "task_not_open"
