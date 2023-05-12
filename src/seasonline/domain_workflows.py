"""Operational workflows: awards, kit stock, incidents, tasks.

Each workflow guards its state machine and cross-field rules in one
transaction: an award's winner must match its category, kit cannot be
issued below zero stock, an incident cannot resolve without a recorded
resolution, and overdue tasks are computed at an explicit date.
"""

from __future__ import annotations

from seasonline.errors import InputError, RefusalError, require_reason
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date


def decide_award(
    repo: Repository, award_id: int, *, awarded_on: str, actor: str, at: str,
    player_id: int | None = None, team_id: int | None = None,
    citation: str = "",
) -> Row:
    parse_date(awarded_on, field="awarded_on")
    with repo.store.transaction():
        award = repo.get("award", award_id)
        if award["status"] not in ("nominated", "shortlisted"):
            raise RefusalError("award_not_open", f"award is {award['status']}")
        category = str(award["category"])
        if category == "player" and player_id is None:
            raise InputError("award_winner", "a player award needs a player")
        if category == "team" and team_id is None:
            raise InputError("award_winner", "a team award needs a team")
        if player_id is not None:
            repo.get("player", player_id)
        if team_id is not None:
            repo.get("team", team_id)
        repo.update(
            "award", award_id,
            {"player_id": player_id, "team_id": team_id,
             "awarded_on": awarded_on, "citation": citation or None},
            actor=actor, at=at,
        )
        return repo.domain_transition(
            "award", award_id, "awarded", actor, at
        )


def shortlist_award(
    repo: Repository, award_id: int, *, actor: str, at: str
) -> Row:
    with repo.store.transaction():
        award = repo.get("award", award_id)
        if award["status"] != "nominated":
            raise RefusalError(
                "award_not_nominated", f"award is {award['status']}"
            )
        return repo.domain_transition(
            "award", award_id, "shortlisted", actor, at
        )


def issue_kit(
    repo: Repository, kit_item_id: int, *, quantity: int,
    actor: str, at: str,
) -> Row:
    if quantity <= 0:
        raise InputError("kit_quantity", "issue quantity must be positive")
    with repo.store.transaction():
        item = repo.get("kit-item", kit_item_id)
        if item["status"] in ("damaged", "retired"):
            raise RefusalError("kit_not_issuable", f"kit is {item['status']}")
        on_hand = int(item["quantity"] or 0)
        if quantity > on_hand:
            raise RefusalError(
                "kit_insufficient",
                f"only {on_hand} on hand, cannot issue {quantity}",
            )
        remaining = on_hand - quantity
        repo.update("kit-item", kit_item_id, {"quantity": remaining},
                    actor=actor, at=at)
        if remaining == 0 and item["status"] == "in-stock":
            return repo.domain_transition(
                "kit-item", kit_item_id, "issued", actor, at
            )
        return repo.get("kit-item", kit_item_id)


def return_kit(
    repo: Repository, kit_item_id: int, *, quantity: int,
    actor: str, at: str, damaged: int = 0,
) -> Row:
    if quantity <= 0 or damaged < 0 or damaged > quantity:
        raise InputError(
            "kit_quantity", "returned quantity positive, damaged within it"
        )
    with repo.store.transaction():
        item = repo.get("kit-item", kit_item_id)
        if item["status"] == "retired":
            raise RefusalError("kit_retired", "retired kit cannot return")
        usable = quantity - damaged
        repo.update(
            "kit-item", kit_item_id,
            {"quantity": int(item["quantity"] or 0) + usable},
            actor=actor, at=at,
        )
        if item["status"] == "issued":
            return repo.domain_transition(
                "kit-item", kit_item_id, "in-stock", actor, at
            )
        return repo.get("kit-item", kit_item_id)


def resolve_incident(
    repo: Repository, incident_id: int, *, resolution: str,
    actor: str, at: str,
) -> Row:
    require_reason(resolution, code="resolution_required")
    with repo.store.transaction():
        incident = repo.get("incident", incident_id)
        if incident["status"] not in ("reported", "investigating"):
            raise RefusalError(
                "incident_not_open", f"incident is {incident['status']}"
            )
        repo.update("incident", incident_id, {"resolution": resolution},
                    actor=actor, at=at)
        return repo.domain_transition(
            "incident", incident_id, "resolved", actor, at
        )


def complete_task(
    repo: Repository, task_id: int, *, actor: str, at: str
) -> Row:
    with repo.store.transaction():
        task = repo.get("task", task_id)
        if task["status"] not in ("open", "in-progress"):
            raise RefusalError("task_not_open", f"task is {task['status']}")
        return repo.domain_transition("task", task_id, "done", actor, at)


def overdue_tasks(repo: Repository, *, as_of: str) -> list[Row]:
    """Open tasks past due at ``as_of``, most overdue first."""
    parse_date(as_of, field="as_of")
    return repo.store.query(
        "SELECT id AS task_id, title, due_on, assignee, priority,"
        " CAST(julianday(?) - julianday(due_on) AS INTEGER) AS days_overdue"
        " FROM tasks WHERE status IN ('open','in-progress')"
        " AND due_on IS NOT NULL AND due_on < ?"
        " ORDER BY due_on, id",
        (as_of, as_of),
    )
