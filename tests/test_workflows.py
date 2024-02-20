from seasonline.errors import InputError, RefusalError
from seasonline.repository import Repository
from tests.factories import (
    ACTOR,
    AT,
    assert_refusals,
    complete_task,
    decide_award,
    issue_kit,
    overdue_tasks,
    refused,
    resolve_incident,
    return_kit,
    shortlist_award,
)


def _award(repo: Repository, setup: dict, name: str, category: str) -> dict:
    return repo.create("award", {
        "season_id": setup["season"]["id"], "name": name,
        "category": category,
    }, actor=ACTOR, at=AT, status="nominated")


def _kit(repo: Repository, setup: dict, description: str,
         item_type: str, quantity: int) -> dict:
    return repo.create("kit-item", {
        "team_id": setup["teams"][0]["id"], "description": description,
        "item_type": item_type, "quantity": quantity,
    }, actor=ACTOR, at=AT, status="in-stock")


def test_award_category_winner_validation(repo: Repository, setup: dict, player: dict) -> None:
    award = _award(repo, setup, "Player of the Season", "player")
    with refused("award_winner", InputError):
        decide_award(repo, award, team_id=int(setup["teams"][0]["id"]))
    shortlist_award(repo, award)
    decided = decide_award(repo, award, player_id=int(player["id"]),
                      citation="18 goals")
    assert decided["status"] == "awarded"
    assert decided["player_id"] == player["id"]
    with refused("award_not_open"):
        decide_award(repo, award, awarded_on="2027-05-31",
                player_id=int(player["id"]))


def test_kit_issue_return_stock(repo: Repository, setup: dict) -> None:
    item = _kit(repo, setup, "Home shirts", "shirts", 15)
    with refused("kit_insufficient"):
        issue_kit(repo, item, 16)
    issued = issue_kit(repo, item, 15)
    assert issued["quantity"] == 0 and issued["status"] == "issued"
    returned = return_kit(repo, item, 15, damaged=2)
    assert returned["quantity"] == 13 and returned["status"] == "in-stock"


def test_incident_resolution_required(repo: Repository) -> None:
    incident = repo.create("incident", {
        "occurred_on": "2026-09-05", "severity": "serious",
        "description": "Floodlight failure",
    }, actor=ACTOR, at=AT, status="reported")
    with refused("resolution_required", InputError):
        resolve_incident(repo, incident, "  ")
    resolved = resolve_incident(repo, incident, "Generator replaced")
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
    rows = overdue_tasks(repo, "2026-09-11")
    assert len(rows) == 1
    assert rows[0]["title"] == "Book cup final venue"
    assert rows[0]["days_overdue"] == 10
    done = complete_task(repo, old)
    assert done["status"] == "done"
    assert overdue_tasks(repo, "2026-09-11") == []


def test_team_award_and_withdrawn_paths(repo: Repository, setup: dict) -> None:
    award = _award(repo, setup, "Fair Play Award", "team")
    with refused("award_winner", InputError):
        decide_award(repo, award)
    decided = decide_award(repo, award, team_id=int(setup["teams"][1]["id"]),
                      citation="fewest disciplinary points")
    assert decided["team_id"] == setup["teams"][1]["id"]
    with refused("award_not_nominated"):
        shortlist_award(repo, award)


def test_kit_damaged_and_retired_refusals(repo: Repository, setup: dict) -> None:
    item = _kit(repo, setup, "Balls", "balls", 5)
    assert_refusals([("kit_quantity", lambda: return_kit(repo, item, 3, damaged=4)),
        ("kit_quantity", lambda: issue_kit(repo, item, 0))])
    repo.domain_transition("kit-item", int(item["id"]), "retired", ACTOR, AT)
    assert_refusals([("kit_not_issuable", lambda: issue_kit(repo, item, 1)),
        ("kit_retired", lambda: return_kit(repo, item, 1))], RefusalError)


def test_task_complete_twice_refused(repo: Repository) -> None:
    task = repo.create("task", {"title": "Print programmes"},
                       actor=ACTOR, at=AT, status="in-progress")
    assert complete_task(repo, task)["status"] == "done"
    with refused("task_not_open"):
        complete_task(repo, task)
