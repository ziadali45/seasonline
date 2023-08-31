"""Live audit adapters over stored rows."""

from __future__ import annotations

from seasonline import audit_adapters
from seasonline.repository import Repository
from tests.factories import make_player, register_approved


def test_roster_audit_clean_unbanded_squad(
        repo: Repository, setup: dict) -> None:
    alpha = setup["teams"][0]
    keeper = make_player(repo, "Gail Keeper", position="goalkeeper",
                         shirt_number=1)
    striker = make_player(repo, "Sam Striker", position="forward",
                          shirt_number=9)
    register_approved(repo, int(keeper["id"]), int(alpha["id"]))
    register_approved(repo, int(striker["id"]), int(alpha["id"]))
    audit = audit_adapters.team_roster_audit(repo, int(alpha["id"]))
    assert audit["team"] == "Alpha"
    assert audit["age_band"] is None
    assert audit["size"] == 2
    assert audit["goalkeepers"] == 1
    assert audit["ok"] is True
    assert audit["issues"] == []
    assert audit["group_counts"] == [["unbanded", 2]]
    assert [(row["player"], row["shirt_number"], row["age_category"])
            for row in audit["players"]] == [
        ("Gail Keeper", 1, "unbanded"), ("Sam Striker", 9, "unbanded")]
    empty = audit_adapters.team_roster_audit(
        repo, int(setup["teams"][1]["id"]))
    assert empty["ok"] is False
    assert empty["issues"] == ["roster_too_small:0<2",
                               "goalkeepers_short:0<1"]
